"""Lightweight Python-only SOPhia demo for Streamlit Community Cloud.

Runs the real pipeline in-process (embedded Qdrant, offline models), so it needs
no separate backend. The React app remains the full product UI.

    pip install -r backend/requirements.txt streamlit
    streamlit run deploy/streamlit/streamlit_app.py
"""

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))
os.environ.setdefault("SOPHIA_DATA_DIR", str(REPO / ".streamlit_data"))
os.environ.setdefault("SOPHIA_RERANKER_BACKEND", "auto")

import streamlit as st  # noqa: E402

from app.core.security import DEMO_USERS  # noqa: E402
from app.main import bootstrap  # noqa: E402
from app.services.generation.answerer import AskOptions, answer_question  # noqa: E402


@st.cache_resource
def _init():
    bootstrap(seed=True)
    return True


st.set_page_config(page_title="SOPhia", page_icon="📘", layout="centered")
_init()
st.title("SOPhia · Policy & SOP Assistant")
user = DEMO_USERS[st.selectbox("Signed in as", list(DEMO_USERS), index=0)]
q = st.text_input("Ask a question about company policies, expense limits, or SOPs...")
if q:
    r = answer_question(q, user, AskOptions(persist=False))
    if r["status"] == "verified":
        st.success(r["verification"])
    elif r["abstained"]:
        st.info(r["abstain_reason"])
    st.markdown(r["answer"])
    for c in r["citations"]:
        with st.expander(f"[{c['n']}] {c['title']} ({c['policy_id']} v{c['version']}) — p.{c['page']}, {c['section']}"):
            st.write(c["text"])
