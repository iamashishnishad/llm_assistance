"""Streamlit web UI for the LLM File Assistant.

Run:  streamlit run app.py

Chat with the assistant and watch each tool call (list_files, read_file,
search_in_file, write_file) as it happens. The sidebar shows the resumes
folder, lets you upload more resumes, and lets you open or download files the
assistant wrote to output/.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import cohere
import streamlit as st
from dotenv import load_dotenv

from fs_tools import list_files
from llm_file_assistant import DEFAULT_MODEL, EXAMPLES, FileAssistant

ROOT = Path(__file__).parent.resolve()
RESUMES_DIR = ROOT / "resumes"
OUTPUT_DIR = ROOT / "output"
MODELS = {
    "Command A": DEFAULT_MODEL,
    "Command R+": "command-r-plus-08-2024",
    "Command R": "command-r-08-2024",
}
TOOL_ICONS = {"list_files": "📂", "read_file": "📄", "search_in_file": "🔍", "write_file": "✍️"}
FILE_ICONS = {".pdf": "📕", ".docx": "📘", ".txt": "📄", ".md": "📝"}

load_dotenv(ROOT / ".env")
st.set_page_config(page_title="LLM File Assistant", page_icon="🗂️", layout="wide")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def format_args(arguments: dict) -> str:
    parts = []
    for key, value in arguments.items():
        if key == "content":
            parts.append(f"content=<{len(value)} chars>")
        else:
            parts.append(f"{key}={value!r}")
    return ", ".join(parts)


def render_step(step: dict) -> None:
    """Show one plan or tool call from the agent's trace."""
    if step["type"] == "plan":
        st.caption(f"💭 {step['text']}")
        return
    failed = isinstance(step["result"], dict) and step["result"].get("success") is False
    icon = "❌" if failed else TOOL_ICONS.get(step["name"], "🔧")
    st.markdown(f"{icon} `{step['name']}({format_args(step['arguments'])})` → {step['summary']}")


def render_trace(steps: list[dict], expanded: bool = False) -> None:
    tool_calls = sum(1 for s in steps if s["type"] == "tool")
    if not tool_calls:
        return
    with st.expander(f"🛠️ {tool_calls} tool call(s)", expanded=expanded):
        for step in steps:
            render_step(step)
        with st.popover("Raw tool results"):
            for step in steps:
                if step["type"] == "tool":
                    st.markdown(f"**{step['name']}**")
                    st.code(json.dumps(step["result"], indent=2, ensure_ascii=False)[:5000], language="json")


def get_assistant(api_key: str, model: str) -> FileAssistant:
    """One assistant per session; rebuilt (fresh conversation) if key or model changes."""
    key = (api_key, model)
    if st.session_state.get("assistant_key") != key:
        st.session_state.assistant = FileAssistant(
            cohere.ClientV2(api_key=api_key), model, ROOT, verbose=False
        )
        st.session_state.assistant_key = key
    return st.session_state.assistant


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.title("🗂️ File Assistant")

    api_key = os.environ.get("COHERE_API_KEY") or os.environ.get("CO_API_KEY")
    if api_key:
        st.success("Cohere API key loaded from .env", icon="🔑")
    else:
        api_key = st.text_input("Cohere API key", type="password",
                                help="Or put COHERE_API_KEY in the .env file.")
    model_label = st.selectbox("Model", list(MODELS))

    if st.button("🗑️ Clear chat", width="stretch"):
        st.session_state.history = []
        st.session_state.pop("assistant_key", None)  # forces a fresh conversation
        st.rerun()

    st.divider()
    resumes = [f for f in list_files(str(RESUMES_DIR)) if "error" not in f]
    st.subheader(f"Resumes ({len(resumes)})")
    for f in resumes:
        st.markdown(f"{FILE_ICONS.get(f['extension'], '📄')} {f['name']}  \n"
                    f"<small style='opacity:.6'>{f['size_human']} · {f['modified'][:10]}</small>",
                    unsafe_allow_html=True)

    uploads = st.file_uploader("Add resumes", type=["pdf", "docx", "txt", "md"],
                               accept_multiple_files=True)
    if uploads:
        RESUMES_DIR.mkdir(exist_ok=True)
        for up in uploads:
            (RESUMES_DIR / Path(up.name).name).write_bytes(up.getvalue())
        st.toast(f"Saved {len(uploads)} file(s) to resumes/")

    st.divider()
    outputs = [f for f in list_files(str(OUTPUT_DIR)) if "error" not in f] if OUTPUT_DIR.exists() else []
    st.subheader(f"Generated files ({len(outputs)})")
    if not outputs:
        st.caption("Files the assistant writes appear here.")
    for f in outputs:
        path = Path(f["path"])
        with st.expander(f"📝 {f['name']}"):
            text = path.read_text(encoding="utf-8", errors="replace")
            st.markdown(text)
            st.download_button("Download", text, file_name=f["name"], key=f"dl_{f['name']}",
                               width="stretch")


# --------------------------------------------------------------------------- #
# Chat
# --------------------------------------------------------------------------- #
st.title("Chat with your resume files")
st.caption("The LLM decides which tools to call: **list_files**, **read_file**, "
           "**search_in_file** and **write_file**. Every call is shown below each answer.")

if "history" not in st.session_state:
    st.session_state.history = []

if not st.session_state.history:
    st.markdown("##### Try one of these")
    cols = st.columns(len(EXAMPLES))
    for col, example in zip(cols, EXAMPLES):
        if col.button(example, width="stretch"):
            st.session_state.pending = example
            st.rerun()

for msg in st.session_state.history:
    with st.chat_message(msg["role"]):
        if msg["role"] == "assistant":
            render_trace(msg.get("steps", []))
        st.markdown(msg["content"])

query = st.chat_input("Ask about the resumes, e.g. 'Who has Kubernetes experience?'")
query = query or st.session_state.pop("pending", None)

if query:
    st.session_state.history.append({"role": "user", "content": query})
    with st.chat_message("user"):
        st.markdown(query)

    with st.chat_message("assistant"):
        if not api_key:
            st.error("Add a Cohere API key in the sidebar first.")
            st.session_state.history.pop()
            st.stop()

        assistant = get_assistant(api_key, MODELS[model_label])
        steps: list[dict] = []
        status = st.status("Thinking…", expanded=True)

        def on_event(kind: str, data: dict) -> None:
            step = {"type": kind, **data}
            steps.append(step)
            with status:
                render_step(step)
            if kind == "tool":
                status.update(label=f"Running tools… ({data['name']})")

        assistant.on_event = on_event
        try:
            answer = assistant.ask(query)
        except cohere.core.ApiError as exc:
            status.update(label="API error", state="error")
            st.error(f"Cohere API error {exc.status_code}: {exc.body}")
            st.session_state.history.pop()
            st.session_state.pop("assistant_key", None)
            st.stop()
        except Exception as exc:  # network errors etc.
            status.update(label="Error", state="error")
            st.error(f"Something went wrong: {exc}")
            st.session_state.history.pop()
            st.session_state.pop("assistant_key", None)
            st.stop()

        n_tools = sum(1 for s in steps if s["type"] == "tool")
        status.update(label=f"Done: {n_tools} tool call(s)", state="complete", expanded=False)
        st.markdown(answer)

    st.session_state.history.append({"role": "assistant", "content": answer, "steps": steps})
    if any(s["type"] == "tool" and s["name"] == "write_file" for s in steps):
        st.rerun()  # refresh the sidebar so new output files show up
