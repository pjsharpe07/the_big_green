"""The chat page. Run from the repo root:

uv run streamlit run chatbot/app.py
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Streamlit puts this file's folder on the path, not the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chatbot.manifest import (  # noqa: E402
    MANIFEST_PATH,
    ManifestError,
    load_marts,
    manifest_is_stale,
)
from chatbot.prompt import build_system_prompt  # noqa: E402
from chatbot.providers import PROVIDERS, ProviderError  # noqa: E402
from chatbot.tools import Toolbox, ToolCall  # noqa: E402
from chatbot.warehouse import (  # noqa: E402
    Warehouse,
    WarehouseError,
    database_path,
)

BOT_NAME = "Nutmeg"  # placeholder; change it here
EXAMPLES = [
    "Who led the league in goals last season?",
    "Which teams outperformed their expected goals the most in 2025?",
    "Which goalkeeper saved the most goals above expected in 2026?",
]


@st.cache_resource(show_spinner="Loading the data...", max_entries=1)
def load_data(database_version: float, manifest_version: float):
    """Reloads when dbt rewrites the database or the manifest."""
    marts = load_marts()
    warehouse = Warehouse(marts.values())
    seasons = warehouse.query("SELECT min(season), max(season) FROM fct_games")
    first, last = seasons.rows[0]
    return marts, warehouse, build_system_prompt(BOT_NAME, marts.values(), first, last)


def modified(path: Path) -> float:
    return path.stat().st_mtime if path.exists() else 0.0


def show_call(call: ToolCall) -> None:
    if call.name == "describe_table":
        st.caption(f"Read the column descriptions for {call.argument}")
        return
    st.code(call.argument, language="sql")
    if call.result is None:
        st.caption(call.text)
        return
    st.dataframe(
        pd.DataFrame(call.result.rows, columns=call.result.columns), hide_index=True
    )
    if call.result.truncated:
        st.caption(f"First {len(call.result.rows)} rows only.")


def show_turn(turn: dict) -> None:
    with st.chat_message(turn["role"]):
        if turn.get("calls"):
            with st.expander("How I got this"):
                for call in turn["calls"]:
                    show_call(call)
        st.markdown(turn["content"])
        if turn.get("model"):
            st.caption(turn["model"])


def pick_model():
    """Sidebar controls. Returns the provider and model, or None if not ready."""
    with st.sidebar:
        provider = st.selectbox("Provider", PROVIDERS, format_func=lambda p: p.label)
        st.caption(provider.where)
        problem = provider.problem()
        if problem:
            st.warning(problem)
            return None
        try:
            model = st.selectbox("Model", provider.models())
        except ProviderError as e:
            st.error(str(e))
            return None
        if st.button("New chat"):
            st.session_state.turns = []
        if manifest_is_stale():
            st.info(
                "The marts files changed after dbt last ran. Run `uv run dbt build` "
                "from nwsl/ so the chatbot sees the changes."
            )
        return provider, model


def main() -> None:
    st.set_page_config(page_title=BOT_NAME, page_icon="⚽")
    st.title(BOT_NAME)
    st.caption("Ask about the NWSL. Data: American Soccer Analysis.")

    try:
        marts, warehouse, system = load_data(
            modified(database_path()), modified(MANIFEST_PATH)
        )
    except (ManifestError, WarehouseError) as e:
        st.error(str(e))
        st.button("Try again")
        return

    turns = st.session_state.setdefault("turns", [])
    choice = pick_model()
    turns = st.session_state.turns
    for turn in turns:
        show_turn(turn)
    if not turns:
        st.markdown("Try one of these:\n" + "\n".join(f"- {q}" for q in EXAMPLES))

    question = st.chat_input("Ask a question", disabled=choice is None)
    if not question or choice is None:
        return
    provider, model = choice
    asked = {"role": "user", "content": question}
    show_turn(asked)

    calls: list[ToolCall] = []
    history = [{"role": t["role"], "content": t["content"]} for t in [*turns, asked]]
    try:
        with st.spinner("Looking it up..."):
            toolbox = Toolbox(warehouse, marts, on_call=calls.append)
            text = provider.answer(model, system, history, toolbox)
    except ProviderError as e:
        # Not saved to the chat, so asking again starts clean.
        st.error(str(e))
        return
    answer = {
        "role": "assistant",
        "content": text,
        "calls": calls,
        "model": f"{provider.label}: {model}",
    }
    show_turn(answer)
    turns += [asked, answer]


main()
