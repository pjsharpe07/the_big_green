"""Tests for the chatbot that need no real data, network or language model."""

import json
from types import SimpleNamespace

import duckdb
import pytest

from chatbot import providers, warehouse as warehouse_module
from chatbot.manifest import ManifestError, load_marts
from chatbot.prompt import build_system_prompt
from chatbot.tools import Toolbox
from chatbot.warehouse import QueryError, Warehouse, WarehouseError


@pytest.fixture
def marts(tmp_path):
    def node(name, folder):
        return {
            "resource_type": "model",
            "original_file_path": f"models\\{folder}\\{name}.sql",
            "schema": f"nwsl_{folder}",
            "alias": name,
            "description": "One row\n per game.",
            "columns": {"season": {"description": "Season year."}},
        }

    path = tmp_path / "manifest.json"
    nodes = {"a": node("fct_games", "marts"), "b": node("stg_games", "staging")}
    path.write_text(json.dumps({"nodes": nodes}))
    return load_marts(path)


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "soccer_data.db"
    with duckdb.connect(str(path)) as con:
        con.execute("CREATE SCHEMA nwsl_marts")
        con.execute(
            "CREATE TABLE nwsl_marts.fct_games AS "
            "SELECT 2016 + range AS season FROM range(500)"
        )
    return path


@pytest.fixture
def warehouse(marts, database):
    return Warehouse(marts.values(), database)


def test_manifest_keeps_only_marts(marts):
    assert list(marts) == ["fct_games"]
    assert marts["fct_games"].description == "One row per game."


def test_missing_manifest(tmp_path):
    with pytest.raises(ManifestError, match="dbt build"):
        load_marts(tmp_path / "nope.json")


def test_prompt_lists_tables(marts):
    prompt = build_system_prompt("Bot", marts.values(), 2016, 2026)
    assert "### fct_games" in prompt and "Columns: season" in prompt


def test_query_and_row_cap(warehouse):
    assert warehouse.query("SELECT min(season) FROM fct_games").rows == [(2016,)]
    result = warehouse.query("SELECT * FROM fct_games;")
    assert len(result.rows) == 100 and result.truncated


def test_database_file_is_released(warehouse, database):
    with duckdb.connect(str(database)) as con:
        con.execute("CREATE TABLE still_writable (a INT)")


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE fct_games",
        "DELETE FROM fct_games",
        "SELECT 1; SELECT 2",
        "ATTACH 'other.db'",
        "SET enable_external_access = true",
        "COPY fct_games TO 'out.csv'",
        "SELECT * FROM read_text('pyproject.toml')",
        "SELECT * FROM 'pyproject.toml'",
        "SELECT * FROM source.nwsl_marts.fct_games",
        "not sql",
        "",
    ],
)
def test_unsafe_or_broken_sql_is_refused(warehouse, sql):
    with pytest.raises(QueryError):
        warehouse.query(sql)
    assert warehouse.query("SELECT count(*) FROM fct_games").rows == [(500,)]


def test_slow_query_is_stopped(warehouse, monkeypatch):
    monkeypatch.setattr(warehouse_module, "TIMEOUT_SECONDS", 0.5)
    with pytest.raises(QueryError, match="Stopped"):
        warehouse.query(
            "SELECT sum(hash(a.range, b.range) % 7) "
            "FROM range(10000000) a, range(10000000) b"
        )


def test_table_missing_from_database(marts, tmp_path):
    path = tmp_path / "empty.db"
    duckdb.connect(str(path)).close()
    with pytest.raises(WarehouseError, match="dbt build"):
        Warehouse(marts.values(), path)


def test_toolbox(warehouse, marts):
    calls = []
    toolbox = Toolbox(warehouse, marts, calls.append)
    good = toolbox.run("describe_table", {"table": 'nwsl_marts."fct_games"'})
    assert "season: Season year." in good.text
    assert toolbox.run("describe_table", {"table": "nope"}).is_error
    assert toolbox.run("run_sql", {}).is_error
    assert toolbox.run("made_up", {"x": "y"}).is_error
    assert len(calls) == 4


def test_openai_compatible_tool_loop(warehouse, marts, monkeypatch):
    """The model asks for a query, gets the rows back, then answers."""
    from openai.types.chat import ChatCompletionMessage

    first = ChatCompletionMessage.model_validate(
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "run_sql",
                        "arguments": '{"sql": "SELECT min(season) s FROM fct_games"}',
                    },
                }
            ],
        }
    )
    replies = [first, ChatCompletionMessage(role="assistant", content="2016")]
    sent = []

    def create(**kwargs):
        sent.append(list(kwargs["messages"]))
        return SimpleNamespace(choices=[SimpleNamespace(message=replies.pop(0))])

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(providers.OpenAICompatible, "_client", lambda self: client)
    provider = providers.OpenAICompatible("Test", "", "TEST_KEY")
    answer = provider.answer(
        "m",
        "system",
        [{"role": "user", "content": "First season?"}],
        Toolbox(warehouse, marts),
    )
    assert answer == "2016"
    assert sent[1][-1] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "content": "s\n2016",
    }
