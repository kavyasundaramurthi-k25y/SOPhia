"""Create or update the SOPhia API Space on Hugging Face (Docker SDK).

    HF_TOKEN=hf_xxx python deploy/huggingface/deploy_space.py <user>/<space> \
        --cors-origin https://<app>.vercel.app [--cors-origin-regex 'https://<app>(-[a-z0-9-]+)?\\.vercel\\.app']

* assembles the Space content (Dockerfile + README metadata + backend/, sample_documents/,
  evaluation/ without local run data) in a temporary folder and uploads it with the Hub API
  (binary PDFs/DOCX are stored correctly, which a plain git push would reject);
* sets the Space secrets from environment variables, never from files:
    SOPHIA_SECRET_KEY        generated if not given (session-token signing key)
    SOPHIA_ADMIN_PASSWORD    required unless --demo-auth: the first administrator's password
    SOPHIA_LLM_API_KEY       optional, with SOPHIA_LLM_PROVIDER / SOPHIA_LLM_MODEL as variables
    SOPHIA_QDRANT_URL        optional Qdrant Cloud cluster (+ SOPHIA_QDRANT_API_KEY)
  and the CORS origins as Space variables.

The token needs write access (https://huggingface.co/settings/tokens). Nothing is printed
or written that contains a secret value.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache", "data", ".eval_data",
                                "*run-*.json", "node_modules")


def assemble(dst: Path) -> None:
    shutil.copy(REPO / "deploy/huggingface/Dockerfile", dst / "Dockerfile")
    shutil.copy(REPO / "deploy/huggingface/README.md", dst / "README.md")
    (dst / "backend").mkdir()
    for f in ("requirements.txt", "requirements-ml.txt", "constraints.txt"):
        shutil.copy(REPO / "backend" / f, dst / "backend" / f)
    shutil.copytree(REPO / "backend/app", dst / "backend/app", ignore=IGNORE)
    shutil.copytree(REPO / "backend/scripts", dst / "backend/scripts", ignore=IGNORE)
    shutil.copytree(REPO / "sample_documents", dst / "sample_documents", ignore=IGNORE)
    shutil.copytree(REPO / "evaluation", dst / "evaluation", ignore=IGNORE)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("space", help="<user-or-org>/<space-name>")
    ap.add_argument("--cors-origin", action="append", default=[], help="allowed frontend origin (repeatable)")
    ap.add_argument("--cors-origin-regex", default="", help="regex for allowed origins, e.g. Vercel previews")
    ap.add_argument("--demo-auth", action="store_true",
                    help="open demo: anyone can sign in as any account, administrator included")
    ap.add_argument("--private", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="assemble the Space folder and list it; upload nothing")
    args = ap.parse_args()

    from huggingface_hub import HfApi

    token = os.environ.get("HF_TOKEN")
    with tempfile.TemporaryDirectory(prefix="sophia-space-") as tmp:
        dst = Path(tmp)
        assemble(dst)
        files = sorted(str(p.relative_to(dst)) for p in dst.rglob("*") if p.is_file())
        print(f"Space content: {len(files)} files, {sum((dst / f).stat().st_size for f in files) / 1e6:.1f} MB")
        if args.dry_run:
            print("\n".join(files[:40]), "..." if len(files) > 40 else "")
            return
        if not token:
            sys.exit("HF_TOKEN is not set (create a write token at https://huggingface.co/settings/tokens)")
        if not args.demo_auth and len(os.environ.get("SOPHIA_ADMIN_PASSWORD", "")) < 12:
            sys.exit("Set SOPHIA_ADMIN_PASSWORD (12+ characters), or pass --demo-auth for an open demo")
        api = HfApi(token=token)
        api.create_repo(args.space, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)

        secrets_to_set = {"SOPHIA_SECRET_KEY": os.environ.get("SOPHIA_SECRET_KEY") or secrets.token_urlsafe(48)}
        for k in ("SOPHIA_ADMIN_PASSWORD", "SOPHIA_LLM_API_KEY", "SOPHIA_QDRANT_URL", "SOPHIA_QDRANT_API_KEY", "SOPHIA_SMTP_PASSWORD"):
            if os.environ.get(k):
                secrets_to_set[k] = os.environ[k]
        existing = {v.key for v in api.get_space_secrets(args.space)} if hasattr(api, "get_space_secrets") else set()
        for k, v in secrets_to_set.items():
            if k == "SOPHIA_SECRET_KEY" and k in existing and not os.environ.get(k):
                continue  # keep the existing signing key (sessions stay valid across deploys)
            api.add_space_secret(args.space, k, v)
        print("secrets set:", ", ".join(secrets_to_set))

        variables = {"SOPHIA_AUTH_MODE": "demo" if args.demo_auth else "password",
                     # the web UI runs on another site, so the session cookie must be sent across sites
                     "SOPHIA_COOKIE_SAMESITE": "none",
                     "SOPHIA_CORS_ORIGINS": json.dumps(args.cors_origin or ["http://localhost:5173"])}
        if args.cors_origin_regex:
            variables["SOPHIA_CORS_ORIGIN_REGEX"] = args.cors_origin_regex
        for k in ("SOPHIA_LLM_PROVIDER", "SOPHIA_LLM_MODEL", "SOPHIA_ADMIN_USERNAME", "SOPHIA_ADMIN_EMAIL", "SOPHIA_APP_URL",
                  "SOPHIA_DEMO_ACCESS_ENABLED", "SOPHIA_SMTP_HOST", "SOPHIA_SMTP_PORT", "SOPHIA_SMTP_USERNAME", "SOPHIA_SMTP_FROM"):
            if os.environ.get(k):
                variables[k] = os.environ[k]
        for k, v in variables.items():
            api.add_space_variable(args.space, k, v)
        print("variables set:", variables)

        api.upload_folder(folder_path=str(dst), repo_id=args.space, repo_type="space",
                          commit_message="Deploy SOPhia API", delete_patterns=["backend/**", "evaluation/**",
                                                                               "sample_documents/**"])
    sub = args.space.replace("/", "-").replace("_", "-").lower()
    print(f"Uploaded. Build logs: https://huggingface.co/spaces/{args.space}  API: https://{sub}.hf.space/docs")


if __name__ == "__main__":
    main()
