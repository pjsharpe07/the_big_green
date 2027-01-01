"""Reads the marts' tables, columns and descriptions from the dbt manifest.

dbt writes nwsl/target/manifest.json on every `dbt build`, `dbt compile` or
`dbt parse`. The descriptions come from the marts YAML, so that stays the single
source of truth: improve a description there, run dbt, and the chatbot knows it.
"""

import json
from dataclasses import dataclass
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[1]
MANIFEST_PATH = REPO_DIR / "nwsl" / "target" / "manifest.json"
MARTS_DIR = REPO_DIR / "nwsl" / "models" / "marts"
MARTS_PREFIX = "models/marts/"


class ManifestError(Exception):
    """The manifest is missing or unusable. The message is written for the user."""


def _clean(text: str) -> str:
    return " ".join(text.split())


@dataclass
class Mart:
    schema: str
    name: str
    description: str
    columns: dict[str, str]  # column name -> description

    def overview(self) -> str:
        """Short form for the system prompt: description and column names."""
        return (
            f"### {self.name}\n{self.description}\nColumns: {', '.join(self.columns)}"
        )

    def details(self) -> str:
        """Long form for the describe_table tool: every column's description."""
        lines = [f"- {name}: {text}" for name, text in self.columns.items()]
        return "\n".join([f"{self.name} columns:", *lines])


def load_marts(path: Path = MANIFEST_PATH) -> dict[str, Mart]:
    if not path.exists():
        raise ManifestError(
            f"No dbt manifest at {path}. Run `uv run dbt build` from nwsl/."
        )
    nodes = json.loads(path.read_text(encoding="utf-8"))["nodes"].values()
    marts = {
        node["alias"]: Mart(
            schema=node["schema"],
            name=node["alias"],
            description=_clean(node["description"]),
            columns={
                name: _clean(column["description"])
                for name, column in node["columns"].items()
            },
        )
        for node in nodes
        if node["resource_type"] == "model"
        and node["original_file_path"].replace("\\", "/").startswith(MARTS_PREFIX)
    }
    if not marts:
        raise ManifestError(f"{path} has no marts. Run `uv run dbt build` from nwsl/.")
    return dict(sorted(marts.items()))


def manifest_is_stale(path: Path = MANIFEST_PATH, marts_dir: Path = MARTS_DIR) -> bool:
    """True if a marts file was edited after dbt last wrote the manifest."""
    written = path.stat().st_mtime
    return any(f.stat().st_mtime > written for f in marts_dir.iterdir())
