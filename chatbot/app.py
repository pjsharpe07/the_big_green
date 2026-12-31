"""The chat page. Run from the repo root:

uv run streamlit run chatbot/app.py
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Streamlit puts this file's folder on the path, not the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chatbot.charts import ChartError, ChartRequest, build_chart  # noqa: E402
from chatbot.chats import Chat, ChatStore  # noqa: E402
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
RECENT_CHATS = 15  # older ones are folded away
EXAMPLES = [
    "Who led the league in goals last season?",
    "Which teams outperformed their expected goals the most in 2025?",
    "Which goalkeeper saved the most goals above expected in 2026?",
    "Plot goals against xG for every team in 2025.",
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


def show_chart(call: ToolCall) -> None:
    dark = st.context.theme.type == "dark"
    try:
        chart = build_chart(ChartRequest(**call.chart), call.result, dark)
    except (ChartError, TypeError):
        # Only possible for a chat saved by an older version of the app.
        st.caption("This saved chart can't be drawn any more. Ask for it again.")
        return
    st.altair_chart(chart, theme=None)


def show_turn(turn: dict) -> None:
    with st.chat_message(turn["role"]):
        if turn.get("calls"):
            with st.expander("How I got this"):
                for call in turn["calls"]:
                    show_call(call)
        st.markdown(turn["content"])
        for call in turn.get("calls", []):
            if call.chart:
                show_chart(call)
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
        if manifest_is_stale():
            st.info(
                "The marts files changed after dbt last ran. Run `uv run dbt build` "
                "from nwsl/ so the chatbot sees the changes."
            )
        return provider, model


def open_chat(store: ChatStore, chat_id: str | None = None) -> None:
    """Show a saved chat, or a new one.

    Chats stay in memory once opened, so one that is still being answered is the
    same object when the user comes back to it.
    """
    opened = st.session_state.setdefault("opened", {})
    chat = opened.get(chat_id) or (store.load(chat_id) if chat_id else None) or Chat()
    opened[chat.id] = st.session_state.chat = chat


def delete_chat(store: ChatStore, chat_id: str) -> None:
    store.delete(chat_id)
    st.session_state.opened.pop(chat_id, None)
    open_chat(store)


def show_saved_chats(store: ChatStore, current: Chat) -> None:
    def chat_button(chat_id: str, title: str) -> None:
        st.button(
            title,
            key=f"chat_{chat_id}",
            type="secondary" if chat_id == current.id else "tertiary",
            on_click=open_chat,
            args=(store, chat_id),
        )

    with st.sidebar:
        st.divider()
        st.button("New chat", icon=":material/add:", on_click=open_chat, args=(store,))
        saved = store.titles()
        if not saved:
            return
        st.subheader("Previous chats")
        for chat_id, title in saved[:RECENT_CHATS]:
            chat_button(chat_id, title)
        if saved[RECENT_CHATS:]:
            with st.expander("Older"):
                for chat_id, title in saved[RECENT_CHATS:]:
                    chat_button(chat_id, title)
        if current.turns and not current.waiting_for:
            with st.popover("Delete this chat", icon=":material/delete:"):
                st.write("This can't be undone.")
                st.button("Delete", on_click=delete_chat, args=(store, current.id))


def start_question() -> None:
    """Runs before the page redraws, so the input is already locked on the next draw.
    Without that, two questions could be answered at once and saved out of order."""
    chat = st.session_state.chat
    chat.waiting_for, chat.error = st.session_state.question, None
    st.session_state.to_answer = chat


def answer_question(chat: Chat, choice, system: str, warehouse, marts, store) -> None:
    question = chat.waiting_for
    calls: list[ToolCall] = []
    try:
        if choice is None:
            raise ProviderError("Pick a provider that is ready, then ask again.")
        provider, model = choice
        with st.spinner("Looking it up..."):
            toolbox = Toolbox(warehouse, marts, on_call=calls.append)
            text = provider.answer(model, system, chat.for_model(question), toolbox)
            answer = {
                "role": "assistant",
                "content": text,
                "calls": calls,
                "model": f"{provider.label}: {model}",
            }
            # Saved before anything is drawn: if the user opened another chat while
            # waiting, Streamlit stops this run at the next st. call.
            chat.turns += [{"role": "user", "content": question}, answer]
            store.save(chat)
    except ProviderError as e:
        # The question isn't saved to the chat, so asking again starts clean.
        chat.error = f"{e}\n\nYour question was: {question}"
    finally:
        chat.waiting_for = None
    st.rerun()  # draws the answer, unlocks the input and lists the chat


@st.fragment(run_every=2)
def wait_for_answer(chat: Chat) -> None:
    """For a chat whose answer is being worked on by an earlier run of the page."""
    if chat.waiting_for is None:
        st.rerun()
    st.caption("Still looking it up...")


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

    store = ChatStore()
    if "chat" not in st.session_state:
        open_chat(store)
    chat = st.session_state.chat
    choice = pick_model()
    show_saved_chats(store, chat)
    for turn in chat.turns:
        show_turn(turn)
    if not chat.turns and not chat.waiting_for:
        st.markdown("Try one of these:\n" + "\n".join(f"- {q}" for q in EXAMPLES))

    if chat.waiting_for:
        show_turn({"role": "user", "content": chat.waiting_for})
    if chat.error:
        st.error(chat.error)

    st.chat_input(
        "Ask a question",
        key="question",
        on_submit=start_question,
        disabled=choice is None or chat.waiting_for is not None,
    )
    if st.session_state.get("to_answer") is chat:
        del st.session_state.to_answer
        answer_question(chat, choice, system, warehouse, marts, store)
    elif chat.waiting_for:
        wait_for_answer(chat)


main()
