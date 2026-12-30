"""Password-mode authentication: sessions, passwords, resets, administration
and what each role may reach."""

import re

import pytest

from app.core import mailer, ratelimit
from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.core.security import DEMO_USERS, check_password, check_password_strength, hash_password
from app.database.session import session_scope
from app.models.orm import AppSetting, AuthSession, PasswordReset, QueryLog, UserAccount

A = "/api/v1/auth"
API = "/api/v1"
WEB = {"X-Requested-With": "sophia-web"}
ADMIN_PW, USER_PW, NEW_PW = "correct-horse-battery", "violet-tractor-moon", "copper-lantern-river"


@pytest.fixture
def pw(client, monkeypatch, tmp_path):
    """Password mode with an administrator and two employees."""
    from app.core.security import ensure_admin_account

    s = get_settings()
    monkeypatch.setattr(s, "auth_mode", "password")
    monkeypatch.setattr(s, "admin_password", ADMIN_PW)
    monkeypatch.setattr(s, "admin_email", "root@example.com")
    ensure_admin_account()
    client.cookies.clear()
    admin = auth(login(client, "admin", ADMIN_PW))
    for name, dept in (("hana", "HR & Benefits"), ("finn", "Finance")):
        r = client.post(f"{A}/accounts", headers=admin, json={
            "username": name, "email": f"{name}@example.com", "display_name": name.title(), "department": dept,
            "departments": [dept], "password": USER_PW, "must_change_password": False})
        assert r.status_code == 201, r.text
    client.cookies.clear()
    yield admin
    client.cookies.clear()
    with session_scope() as db:
        db.query(AuthSession).filter(AuthSession.username.not_in(list(DEMO_USERS))).delete()  # the shared demo users stay signed in
        for t in (UserAccount, PasswordReset, AppSetting):
            db.query(t).delete()


def login(client, name, password):
    return client.post(f"{A}/login", json={"username": name, "password": password})


def auth(response) -> dict:
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


# ----------------------------------------------------------------- passwords
def test_passwords_are_argon2id_and_old_hashes_are_upgraded_at_sign_in(client, pw):
    import hashlib

    assert hash_password(USER_PW).startswith("$argon2id$")
    old = f"scrypt${'ab' * 16}$" + hashlib.scrypt(USER_PW.encode(), salt=bytes.fromhex("ab" * 16), n=2**14, r=8, p=1).hex()
    assert check_password(USER_PW, old) and not check_password("wrong", old) and not check_password("x", "garbage")
    with session_scope() as db:
        db.get(UserAccount, "hana").password_hash = old
    auth(login(client, "hana", USER_PW))
    with session_scope() as db:
        assert db.get(UserAccount, "hana").password_hash.startswith("$argon2id$")


@pytest.mark.parametrize("bad", ["short", "aaaaaaaaaaaaaaaa", "password123456", "Welcome-2026-!", "hana.miller12"])
def test_weak_passwords_are_refused(bad):
    with pytest.raises(ValidationFailed):
        check_password_strength(bad, "hana.miller", "hana.miller@example.com", "Hana Miller")


def test_strong_passwords_are_accepted():
    for good in (ADMIN_PW, USER_PW, NEW_PW, "a-long-enough-password"):
        check_password_strength(good, "hana", "hana@example.com", "Hana")


# ------------------------------------------------------------------ sessions
def test_sign_in_with_email_sets_a_protected_cookie(client, pw):
    r = login(client, "HANA@example.com", USER_PW)
    assert r.status_code == 200 and r.json()["expires_in"] <= 3600
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/api/v1/auth" in cookie
    assert client.cookies["sophia_refresh"] not in r.text  # the refresh token is never in the body
    assert "hash" not in r.text and r.headers["cache-control"] == "no-store"
    with session_scope() as db:
        assert db.get(UserAccount, "hana").last_login_at is not None
        assert client.cookies["sophia_refresh"] not in [s.token_hash for s in db.query(AuthSession)]


def test_cookie_is_secure_in_production(client, pw, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert "Secure" in login(client, "hana", USER_PW).headers["set-cookie"]


def test_refresh_rotates_and_reuse_ends_the_session(client, pw, monkeypatch):
    login(client, "hana", USER_PW)
    first = client.cookies["sophia_refresh"]
    assert client.post(f"{A}/refresh").status_code == 403  # no custom header: refused as a possible cross-site request
    r = client.post(f"{A}/refresh", headers=WEB)
    h = auth(r)
    second = client.cookies["sophia_refresh"]
    assert second != first and client.get(f"{A}/me", headers=h).status_code == 200

    client.cookies.clear()
    cookie = {"Cookie": f"sophia_refresh={first}", **WEB}
    again = client.post(f"{A}/refresh", headers=cookie)  # a second tab, moments later
    assert again.status_code == 200 and "set-cookie" not in again.headers
    monkeypatch.setattr("app.core.sessions._ROTATION_GRACE_S", -1)
    assert client.post(f"{A}/refresh", headers=cookie).status_code == 401  # replayed later: treated as stolen
    assert client.get(f"{A}/me", headers=h).status_code == 401
    assert client.post(f"{A}/refresh", headers={"Cookie": f"sophia_refresh={second}", **WEB}).status_code == 401


def test_logout_revokes_the_session_on_the_server(client, pw):
    h = auth(login(client, "hana", USER_PW))
    token = client.cookies["sophia_refresh"]
    assert client.post(f"{A}/logout", headers=h | WEB).status_code == 204
    assert client.get(f"{A}/me", headers=h).status_code == 401
    assert client.post(f"{A}/refresh", headers={"Cookie": f"sophia_refresh={token}", **WEB}).status_code == 401


def test_expired_and_forged_access_tokens_are_refused(client, pw, monkeypatch):
    good = login(client, "hana", USER_PW).json()["token"]
    body, sig = good.split(".")
    admin_body = pw["Authorization"].split()[1].split(".")[0]
    for bad in (f"{admin_body}.{sig}", f"{body}.x", "a.b", "", "ä.ö"):
        assert client.get(f"{A}/me", headers={"Authorization": f"Bearer {bad}".encode()}).status_code == 401
    monkeypatch.setattr("app.core.sessions.time.time", lambda: 4e9)
    assert client.get(f"{A}/me", headers={"Authorization": f"Bearer {good}"}).status_code == 401


def test_account_locks_after_repeated_failures_without_saying_so(client, pw):
    client.patch(f"{A}/settings", headers=pw, json={"lockout_attempts": 3})
    messages = {login(client, "hana", f"wrong{i}").json()["message"] for i in range(3)}
    locked = login(client, "hana", USER_PW)
    unknown = login(client, "nobody", USER_PW)
    assert locked.status_code == unknown.status_code == 401
    assert messages == {locked.json()["message"]} == {unknown.json()["message"]}
    # an administrator's password reset also unlocks
    client.patch(f"{A}/accounts/hana", headers=pw, json={"password": NEW_PW})
    assert login(client, "hana", NEW_PW).status_code == 200


# ---------------------------------------------------------- password changes
def test_change_password_ends_other_sessions(client, pw):
    one, two = auth(login(client, "hana", USER_PW)), auth(login(client, "hana", USER_PW))
    change = lambda cur, new: client.post(f"{A}/change-password", headers=two, json={"current_password": cur, "new_password": new})  # noqa: E731
    assert change("wrong", NEW_PW).status_code == 422
    assert change(USER_PW, USER_PW).status_code == 422
    assert change(USER_PW, "password123456").status_code == 422
    assert change(USER_PW, NEW_PW).status_code == 204
    assert client.get(f"{A}/me", headers=one).status_code == 401
    assert client.get(f"{A}/me", headers=two).status_code == 200
    assert login(client, "hana", USER_PW).status_code == 401 and login(client, "hana", NEW_PW).status_code == 200


def test_temporary_password_must_be_replaced_first(client, pw):
    client.patch(f"{A}/accounts/hana", headers=pw, json={"password": NEW_PW})
    r = login(client, "hana", NEW_PW)
    h = auth(r)
    assert r.json()["user"]["must_change_password"] is True
    blocked = client.get(f"{API}/documents", headers=h)
    assert blocked.status_code == 403 and blocked.json()["error"] == "password_change_required"
    assert client.post(f"{API}/chat/query", headers=h, json={"question": "annual leave?"}).status_code == 403
    assert client.post(f"{A}/change-password", headers=h, json={"current_password": NEW_PW, "new_password": USER_PW}).status_code == 204
    assert client.get(f"{API}/documents", headers=h).status_code == 200


def outbox():
    return sorted((get_settings().data_dir / "outbox").glob("*.txt"))


def test_forgot_password_single_use_and_no_enumeration(client, pw, caplog):
    before = set(outbox())
    known = client.post(f"{A}/forgot-password", json={"email": "hana@example.com"})
    unknown = client.post(f"{A}/forgot-password", json={"email": "ghost@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (202, known.json())
    [mail] = set(outbox()) - before
    token = re.search(r"/reset-password#token=(\S+)", mail.read_text(encoding="utf-8"))[1]
    assert token not in caplog.text and "hana@example.com" not in caplog.text
    session = auth(login(client, "hana", USER_PW))

    reset = lambda t, p: client.post(f"{A}/reset-password", json={"token": t, "new_password": p}).status_code  # noqa: E731
    assert reset(token, "password123456") == 422  # a weak password does not use up the link
    assert reset(token, NEW_PW) == 204
    assert reset(token, USER_PW) == 422
    assert reset("x" * 43, USER_PW) == 422
    assert client.get(f"{A}/me", headers=session).status_code == 401
    assert login(client, "hana", NEW_PW).status_code == 200


def test_reset_links_expire_and_newer_links_replace_older_ones(client, pw, monkeypatch):
    link = lambda: client.post(f"{A}/accounts/hana/reset-link", headers=pw).json()["link"].split("token=")[1]  # noqa: E731
    old, new = link(), link()
    reset = lambda t: client.post(f"{A}/reset-password", json={"token": t, "new_password": NEW_PW}).status_code  # noqa: E731
    assert reset(old) == 422
    from datetime import UTC, datetime

    with monkeypatch.context() as m:
        m.setattr("app.core.sessions.now", lambda: datetime(2100, 1, 1, tzinfo=UTC))
        assert reset(new) == 422
    assert reset(new) == 204


def test_production_without_mail_server_does_not_pretend_to_send(client, pw, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    before = outbox()
    assert client.get(f"{A}/config").json()["password_reset"] == "admin"
    assert client.post(f"{A}/forgot-password", json={"email": "hana@example.com"}).status_code == 202
    assert outbox() == before


def test_reset_mail_goes_out_over_smtp_when_configured(client, pw, monkeypatch):
    sent = []

    class Smtp:
        def __init__(self, host, port, timeout): sent.append((host, port))
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context): sent.append("tls")
        def login(self, u, p): sent.append("login")
        def send_message(self, m): sent.append(m)

    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "mail.example.com")
    monkeypatch.setattr(s, "smtp_username", "u")
    monkeypatch.setattr(mailer.smtplib, "SMTP", Smtp)
    client.post(f"{A}/forgot-password", json={"email": "hana@example.com"})
    assert sent[:3] == [("mail.example.com", 587), "tls", "login"] and "#token=" in sent[3].get_content()


def test_password_endpoints_are_rate_limited(client, pw, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset()
    codes = [client.post(f"{A}/forgot-password", json={"email": f"p{i}@example.com"}).status_code for i in range(6)]
    ratelimit.reset()
    assert codes[:5] == [202] * 5 and codes[5] == 429


# ------------------------------------------------------------ administration
def test_admin_manages_accounts(client, pw):
    rows = client.get(f"{A}/accounts", headers=pw)
    assert "password_hash" not in rows.text and "argon2" not in rows.text
    row = next(r for r in rows.json() if r["username"] == "hana")
    assert row["uid"] and row["created_at"] and row["updated_at"] and row["email"] == "hana@example.com"
    names = lambda **p: [r["username"] for r in client.get(f"{A}/accounts", headers=pw, params=p).json()]  # noqa: E731
    assert names(q="HAN") == ["hana"] and names(q="%") == [] and names(department="Finance") == ["finn"]

    dup = {"email": "Hana@Example.com", "display_name": "Copy", "department": "Finance", "password": USER_PW}
    assert client.post(f"{A}/accounts", headers=pw, json=dup).status_code == 409
    assert client.patch(f"{A}/accounts/finn", headers=pw, json={"email": "hana@example.com"}).status_code == 409
    r = client.post(f"{A}/accounts", headers=pw, json=dup | {"email": "nora@example.com"})
    assert r.status_code == 201 and r.json()["username"] == "nora@example.com" and r.json()["must_change_password"]
    assert client.post(f"{A}/accounts", headers=pw, json=dup | {"email": "not-an-address"}).status_code == 422
    assert client.post(f"{A}/accounts", headers=pw, json=dup | {"email": "g@example.com", "username": "guest-1"}).status_code == 422

    assert client.patch(f"{A}/accounts/finn", headers=pw, json={"active": False}).json()["active"] is False
    assert names(status="inactive") == ["finn"]
    assert client.patch(f"{A}/accounts/admin", headers=pw, json={"role": "employee"}).status_code == 422


def test_role_and_department_changes_apply_to_running_sessions(client, pw):
    h = auth(login(client, "hana", USER_PW))
    assert client.get(f"{API}/documents/HR-CNF-009_v1.0", headers=h).status_code == 200
    client.patch(f"{A}/accounts/hana", headers=pw, json={"department": "Finance", "departments": ["Finance"]})
    assert client.get(f"{API}/documents/HR-CNF-009_v1.0", headers=h).status_code == 404


ADMIN_ONLY = [("GET", "/auth/accounts"), ("POST", "/auth/accounts"), ("PATCH", "/auth/accounts/finn"),
              ("POST", "/auth/accounts/finn/reset-link"), ("POST", "/auth/accounts/finn/sign-out"), ("GET", "/auth/settings"),
              ("PATCH", "/auth/settings"), ("GET", "/analytics/overview"), ("POST", "/documents/upload"),
              ("PATCH", "/documents/FIN-POL-003_v4.0"), ("DELETE", "/documents/FIN-POL-003_v4.0"),
              ("POST", "/documents/FIN-POL-003_v4.0/reindex"), ("POST", "/documents/FIN-POL-003_v4.0/activate"),
              ("GET", "/system/metrics"), ("GET", "/analytics/retrieval"), ("POST", "/retrieval/search"),
              ("POST", "/retrieval/evaluate"), ("GET", "/retrieval/evaluation")]


@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY)
def test_employees_and_demo_users_cannot_call_admin_endpoints(client, pw, method, path):
    client.patch(f"{A}/settings", headers=pw, json={"demo_access": True})
    kwargs = {"files": {"file": ("a.md", b"# A")}} if path.endswith("upload") else {"json": {
        "email": "a@example.com", "display_name": "A", "department": "Finance", "password": USER_PW, "query": "leave"}} if method != "GET" and method != "DELETE" else {}
    if path == "/auth/settings" and method == "PATCH":
        kwargs = {"json": {"demo_access": False}}
    for h in (auth(login(client, "hana", USER_PW)), auth(client.post(f"{A}/demo"))):
        assert client.request(method, API + path, headers=h, **kwargs).status_code == 403
    assert client.request(method, API + path, **kwargs).status_code == 401


# --------------------------------------------------------------------- demo
def test_demo_visitors_see_only_public_documents_of_one_department(client, pw):
    assert client.post(f"{A}/demo").status_code == 404
    client.patch(f"{A}/settings", headers=pw, json={"demo_access": True, "demo_department": "HR & Benefits"})
    assert client.get(f"{A}/config").json()["demo_access"] is True
    one, two = auth(client.post(f"{A}/demo")), auth(client.post(f"{A}/demo"))
    docs = client.get(f"{API}/documents", headers=one).json()
    assert docs and all(d["department"] == "HR & Benefits" and d["visibility"] == "public" for d in docs)
    for hidden in ("HR-CNF-009_v1.0", "FIN-POL-003_v4.0"):
        for tail in ("", "/pages", "/chunks", "/versions", "/related", "/file"):
            assert client.get(f"{API}/documents/{hidden}{tail}", headers=one).status_code == 404
    r = client.post(f"{API}/chat/query", headers=one, json={"question": "What is the international travel per diem limit?"}).json()
    assert all(s["department"] == "HR & Benefits" for s in r["sources"] + r["citations"]) and "95" not in r["answer"]
    assert client.get(f"{API}/chat/history", headers=two).json() == []  # visitors do not share a history
    assert client.get(f"{API}/chat/history/{r['query_id']}", headers=two).status_code == 404
    client.patch(f"{A}/settings", headers=pw, json={"demo_access": False})
    assert client.get(f"{API}/documents", headers=one).status_code == 401


# -------------------------------------------------------------- departments
RESTRICTED = "HR-CNF-009"
SALARY_Q = "What is the merit increase budget for the annual salary review?"


def test_restricted_department_isolation_across_every_endpoint(client, pw):
    hr, fin = auth(login(client, "hana", USER_PW)), auth(login(client, "finn", USER_PW))
    allowed = client.post(f"{API}/chat/query", headers=hr, json={"question": SALARY_Q}).json()
    assert not allowed["abstained"] and allowed["citations"][0]["policy_id"] == RESTRICTED
    for scope in ({}, {"department": "HR & Benefits"}, {"version_scope": "all"}, {"department": "HR & Benefits", "version_scope": "historical"}):
        r = client.post(f"{API}/chat/query", headers=fin, json={"question": SALARY_Q, **scope})
        assert RESTRICTED not in r.text and "Compensation" not in r.text and "6%" not in r.text
    with client.stream("POST", f"{API}/chat/stream", headers=fin, json={"question": SALARY_Q}) as s:
        assert RESTRICTED not in "".join(s.iter_text())
    assert RESTRICTED not in client.get(f"{API}/documents", headers=fin, params={"q": "compensation"}).text
    doc = f"{RESTRICTED}_v1.0"
    chunk = allowed["citations"][0]["chunk_id"]
    for tail in ("", "/pages", "/chunks", "/versions", "/related", "/file", f"/chunk/{chunk}"):
        assert client.get(f"{API}/documents/{doc}{tail}", headers=fin).status_code == 404, tail
        assert client.get(f"{API}/documents/{doc}{tail}", headers=hr).status_code == 200, tail
    assert client.get(f"{API}/documents/compare", headers=fin, params={"old": doc, "new": doc}).status_code == 404
    # a chunk cannot be reached through a document the user may read either
    assert client.get(f"{API}/documents/FIN-POL-003_v4.0/chunk/{chunk}", headers=fin).status_code == 404
    assert RESTRICTED not in client.get(f"{API}/analytics/dashboard", headers=fin).text
    assert client.get(f"{API}/chat/history/{allowed['query_id']}", headers=fin).status_code == 404


def test_history_hides_answers_from_documents_the_user_lost_access_to(client, pw):
    h = auth(login(client, "hana", USER_PW))
    r = client.post(f"{API}/chat/query", headers=h, json={"question": SALARY_Q}).json()
    url = f"{API}/chat/history/{r['query_id']}"
    assert RESTRICTED in client.get(url, headers=h).text
    client.patch(f"{A}/accounts/hana", headers=pw, json={"department": "Finance", "departments": []})
    later = client.get(url, headers=h)
    assert later.status_code == 200 and RESTRICTED not in later.text and "6%" not in later.text
    with session_scope() as db:
        assert RESTRICTED in str(db.get(QueryLog, r["query_id"]).response)  # the log itself is unchanged


# ---------------------------------------------------------------- migration
def test_database_of_an_earlier_version_is_upgraded_in_place(tmp_path, monkeypatch):
    import sqlite3

    from app.database import session as dbs

    f = tmp_path / "old.db"
    con = sqlite3.connect(f)
    con.execute("CREATE TABLE user_accounts (username VARCHAR(64) PRIMARY KEY, display_name VARCHAR(128) NOT NULL, role VARCHAR(16) NOT NULL,"
                " department VARCHAR(64) NOT NULL, departments JSON NOT NULL, password_hash VARCHAR(256) NOT NULL, active BOOLEAN NOT NULL,"
                " created_at DATETIME NOT NULL)")
    con.execute("INSERT INTO user_accounts VALUES ('old','Old','employee','Finance','[]','scrypt$00$00',1,'2026-01-01 00:00:00')")
    con.commit()
    con.close()
    monkeypatch.setattr(get_settings(), "database_url", f"sqlite:///{f}")
    engine, maker = dbs._engine, dbs._SessionLocal
    dbs._engine = dbs._SessionLocal = None
    try:
        dbs.init_db()
        dbs.init_db()  # running it again changes nothing
        with dbs.session_scope() as db:
            a = db.get(UserAccount, "old")
            assert a.uid and a.email is None and a.active
    finally:
        dbs._engine.dispose()
        dbs._engine, dbs._SessionLocal = engine, maker
