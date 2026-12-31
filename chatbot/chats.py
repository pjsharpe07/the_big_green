"""Saves chats on this computer, so they can be reopened later.

They live in chats.db in the repo root (ignored by git) rather than in data/,
because data/ can be deleted and rebuilt and chats can't.
"""

import json
import sqlite3
import uuid
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from chatbot.manifest import REPO_DIR
from chatbot.tools import ToolCall

CHATS_PATH = REPO_DIR / "chats.db"
TITLE_LENGTH = 60


@dataclass
class Chat:
    """`turns` holds dicts with role and content; answers also have calls and model."""

    turns: list[dict] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    # Only while the app is open; not saved.
    waiting_for: str | None = None  # the question being answered
    error: str | None = None

    @property
    def title(self) -> str:
        """The first question, shortened."""
        text = " ".join(self.turns[0]["content"].split()) if self.turns else "New chat"
        if len(text) <= TITLE_LENGTH:
            return text
        return text[: TITLE_LENGTH - 3].rstrip() + "..."

    def for_model(self, question: str) -> list[dict]:
        """The conversation as plain text turns, ending with a new question.

        Models don't see their earlier tool calls, so charts are described in the
        next user turn. That lets the user say "make that a line chart".
        """
        history, charts = [], []
        for turn in [*self.turns, {"role": "user", "content": question}]:
            content = turn["content"]
            if turn["role"] == "user" and charts:
                content = (
                    "<charts_shown_with_your_last_answer>\n"
                    + "\n".join(charts)
                    + f"\n</charts_shown_with_your_last_answer>\n\n{content}"
                )
            history.append({"role": turn["role"], "content": content})
            charts = [
                json.dumps(
                    {"sql": c.argument} | {k: v for k, v in c.chart.items() if v}
                )
                for c in turn.get("calls", [])
                if c.chart
            ]
        return history


class ChatStore:
    def __init__(self, path: Path = CHATS_PATH):
        self.path = path
        with closing(self._connect()) as con, con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS chats "
                "(id TEXT PRIMARY KEY, title TEXT, updated_at TEXT, turns TEXT)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def save(self, chat: Chat) -> None:
        turns = [
            {**turn, "calls": [asdict(call) for call in turn.get("calls", [])]}
            for turn in chat.turns
        ]
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as con, con:
            con.execute(
                "INSERT OR REPLACE INTO chats VALUES (?, ?, ?, ?)",
                (chat.id, chat.title, now, json.dumps(turns)),
            )

    def titles(self) -> list[tuple[str, str]]:
        """(id, title) of every chat, latest first."""
        with closing(self._connect()) as con:
            return con.execute(
                "SELECT id, title FROM chats ORDER BY updated_at DESC"
            ).fetchall()

    def load(self, chat_id: str) -> Chat | None:
        with closing(self._connect()) as con:
            row = con.execute(
                "SELECT turns FROM chats WHERE id = ?", (chat_id,)
            ).fetchone()
        if row is None:
            return None
        turns = json.loads(row[0])
        for turn in turns:
            turn["calls"] = [ToolCall.from_dict(call) for call in turn["calls"]]
        return Chat(turns, chat_id)

    def delete(self, chat_id: str) -> None:
        with closing(self._connect()) as con, con:
            con.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
