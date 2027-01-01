"""Tests for the chatbot that need no real data, network or language model."""

import json
from types import SimpleNamespace

import duckdb
import pytest

from chatbot import providers, warehouse as warehouse_module
from chatbot.charts import ChartError, ChartRequest, _place_labels, build_chart
from chatbot.chats import Chat, ChatStore
from chatbot.manifest import ManifestError, load_marts
from chatbot.prompt import build_system_prompt
from chatbot.tools import Toolbox
from chatbot.warehouse import QueryError, QueryResult, Warehouse, WarehouseError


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


def test_results_are_json_ready(warehouse):
    sql = """SELECT 1.5::DECIMAL(4,2) AS a, DATE '2025-03-14' AS b, [1, 2] AS c,
        'nan'::DOUBLE AS d, TIMESTAMPTZ '2025-03-14 18:00:00+00' AS e"""
    rows = warehouse.query(sql).rows
    assert rows == [(1.5, "2025-03-14", [1, 2], None, "2025-03-14 18:00:00+00:00")]
    json.dumps(rows, allow_nan=False)


PLAYERS = QueryResult(
    ["player", "season", "goals", "xg", "day"],
    [
        ("Ana", 2024, 10, 8.5, "2024-03-16"),
        ("Bea", 2024, 4, 6.1, "2024-03-17"),
        ("Ana", 2025, 7, 9.0, "2025-03-16"),
        ("Bea", 2025, 9, -1.0, "2025-03-17"),
    ],
    False,
)


@pytest.mark.parametrize(
    "arguments",
    [
        {"chart_type": "bar", "x": "season", "y": "goals", "color": "player"},
        {"chart_type": "bar", "x": "player", "y": "goals", "color": "season"},
        {"chart_type": "bar", "x": "day", "y": "xg", "reference": "average"},
        {"chart_type": "line", "x": "day", "y": "goals"},
        {
            "chart_type": "line",
            "x": "SEASON",
            "y": "goals",
            "color": "player",
            "highlight": "ana",
        },
        {
            "chart_type": "scatter",
            "x": "xg",
            "y": "goals",
            "label": "player",
            "highlight": ["Bea"],
            "reference": "diagonal",
        },
        {"chart_type": "histogram", "x": "goals", "y": None, "reference": "average"},
        {"chart_type": "box", "x": "season", "y": "goals"},
        {
            "chart_type": "box",
            "x": "player",
            "y": "goals",
            "label": "day",
            "highlight": ["2025-03-16"],
            "reference": "average",
        },
        {"chart_type": "heatmap", "x": "season", "y": "player", "value": "xg"},
    ],
)
@pytest.mark.parametrize("dark", [False, True])
def test_charts_draw(arguments, dark):
    request = ChartRequest.from_arguments({"title": "T", **arguments})
    spec = build_chart(request, PLAYERS, dark).to_dict()  # checks it against the schema
    json.dumps(spec)


@pytest.mark.parametrize(
    "arguments, message",
    [
        ({"chart_type": "pie", "x": "player"}, "must be one of"),
        ({"chart_type": "bar"}, "Missing: x"),
        ({"chart_type": "bar", "x": "player"}, "needs `y`"),
        ({"chart_type": "bar", "x": "nope", "y": "goals"}, "no column nope"),
        ({"chart_type": "bar", "x": "season", "y": "player"}, "numeric"),
        ({"chart_type": "bar", "x": "player", "y": "goals"}, "More than one row"),
        (
            {"chart_type": "bar", "x": "day", "y": "goals", "highlight": ["x"]},
            "Can't highlight x",
        ),
        (
            {"chart_type": "scatter", "x": "xg", "y": "goals", "color": "day"},
            "at most 3",
        ),
    ],
)
def test_bad_charts_say_why(arguments, message):
    with pytest.raises(ChartError, match=message):
        request = ChartRequest.from_arguments({"title": "T", **arguments})
        build_chart(request, PLAYERS)


def test_box_and_whisker_numbers():
    rows = [("FW", n) for n in (1, 2, 3, 4, 5, 20)] + [("GK", 7)]
    request = ChartRequest("box", "T", "position", "goals")
    chart = build_chart(request, QueryResult(["position", "goals"], rows, False))
    spec = chart.to_dict()
    layers = [spec["datasets"][layer["data"]["name"]] for layer in spec["layer"]]
    forwards, keeper = layers[0]
    assert (forwards["q1"], forwards["y"], forwards["q3"]) == (2.25, 3.5, 4.75)
    assert (forwards["bottom"], forwards["top"], forwards["count"]) == (1, 5, 6)
    assert keeper["q1"] == keeper["q3"] == 7
    assert layers[-1] == [{"x": "FW", "y": 20}]  # the outlier


def test_scatter_names_do_not_overlap():
    close = [{"x": 5 + i / 100, "y": 5, "label": "Racing Louisville"} for i in range(9)]
    rows = [{"x": 0, "y": 0, "label": "A"}, {"x": 9, "y": 9, "label": "B"}, *close]
    assert 2 < len(_place_labels(rows, [])) < len(rows)
    (last,) = _place_labels(rows, ["B"])  # top right, so its name points inwards
    assert last["label"] == "B" and last["align"] != "left"
    assert len(_place_labels(rows, ["Racing Louisville"])) == len(close)


def test_make_chart_tool(warehouse, marts):
    toolbox = Toolbox(warehouse, marts)
    arguments = {"chart_type": "histogram", "title": "Seasons", "x": "season"}
    good = toolbox.run(
        "make_chart", {**arguments, "sql": "SELECT season FROM fct_games"}
    )
    # More rows than run_sql allows, but the model only reads a few of them.
    assert not good.is_error and len(good.result.rows) == 500
    assert len(good.text.splitlines()) < 25
    bad = toolbox.run("make_chart", {**arguments, "sql": "SELECT nope"})
    assert bad.is_error and bad.chart is None
    too_many = "SELECT a.season FROM fct_games a, fct_games b"
    assert "more than" in toolbox.run("make_chart", {**arguments, "sql": too_many}).text


def test_saved_chats(warehouse, marts, tmp_path):
    chart = Toolbox(warehouse, marts).run(
        "make_chart",
        {
            "sql": "SELECT season, 1 AS n FROM fct_games LIMIT 3",
            "chart_type": "bar",
            "title": "Bars",
            "x": "season",
            "y": "n",
        },
    )
    chat = Chat(
        [
            {"role": "user", "content": "Plot " + "it " * 50},
            {"role": "assistant", "content": "Done", "calls": [chart], "model": "m"},
        ]
    )
    store = ChatStore(tmp_path / "chats.db")
    store.save(chat)
    store.save(Chat([{"role": "user", "content": "Later"}]))
    store.save(chat)  # saving again moves it to the top, without a copy
    assert [title for _, title in store.titles()] == [chat.title, "Later"]
    assert len(chat.title) <= 60

    loaded = store.load(chat.id)
    call = loaded.turns[1]["calls"][0]
    build_chart(ChartRequest(**call.chart), call.result)
    assert call.chart == chart.chart

    history = loaded.for_model("Make it a line")
    assert history[1] == {"role": "assistant", "content": "Done"}
    assert '"title": "Bars"' in history[2]["content"]
    assert history[2]["content"].endswith("Make it a line")

    store.delete(chat.id)
    assert store.load(chat.id) is None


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
