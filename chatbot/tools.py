"""The tools every model gets, whichever provider runs it."""

from collections.abc import Callable
from dataclasses import asdict, dataclass

from chatbot.charts import (
    CHART_TYPES,
    MAX_CHART_ROWS,
    REFERENCES,
    ChartError,
    ChartRequest,
    build_chart,
)
from chatbot.manifest import Mart
from chatbot.warehouse import QueryError, QueryResult, Warehouse

CHART_PREVIEW_ROWS = 20  # how much of a chart's data the model reads back


@dataclass
class ToolSpec:
    name: str
    description: str
    properties: dict[str, dict]  # JSON schema of each argument
    required: list[str]  # the first one is what the app shows for a call

    @property
    def schema(self) -> dict:
        return {
            "type": "object",
            "properties": self.properties,
            "required": self.required,
            "additionalProperties": False,
        }

    def as_function(self) -> dict:
        """The function-calling format OpenAI, xAI and Ollama share."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.schema,
            },
        }


def _text(description: str, **extra) -> dict:
    return {"type": "string", "description": description, **extra}


TOOL_SPECS = [
    ToolSpec(
        "describe_table",
        "Get the description of every column in one table, including units and "
        "caveats. Call this before querying a table for the first time.",
        {"table": _text("Table name, e.g. fct_player_team_season")},
        ["table"],
    ),
    ToolSpec(
        "run_sql",
        "Run one read-only DuckDB SELECT statement against the NWSL tables and get "
        "the rows back.",
        {"sql": _text("A single DuckDB SELECT statement")},
        ["sql"],
    ),
    ToolSpec(
        "make_chart",
        "Draw a chart from a query and show it to the user under your answer. Types: "
        "bar (rankings, comparisons), line (change over seasons or matchdays), "
        "scatter (how two stats relate), histogram (spread of one stat), box (box and "
        "whisker: compare the spread of a stat between groups, e.g. positions), "
        "heatmap (one stat across two categories, e.g. team by season). The query "
        "returns one row per bar, point or cell; for histogram and box, one row per "
        "player, team or game, not aggregated. To compare several stats, return them as rows (UNION "
        "ALL) with a column naming the stat, and use that as color.",
        {
            "sql": _text(
                "A single DuckDB SELECT statement returning the data to draw. Bars "
                "with names keep the ORDER BY order, first at the top."
            ),
            "chart_type": _text("Kind of chart", enum=CHART_TYPES),
            "title": _text(
                "What the chart shows, with the season and any minimum, e.g. Goals "
                "vs xG, 2025 (min. 900 minutes)"
            ),
            "x": _text(
                "Column for the x axis. For a bar or box chart, the category (team, "
                "position, season); names are put down the side automatically."
            ),
            "y": _text(
                "Column for the y axis. For a bar or box chart, the number. Leave out "
                "for a histogram."
            ),
            "color": _text(
                "Column that splits the data into colored groups or separate lines"
            ),
            "label": _text(
                "Scatter or box: column naming each point, e.g. player_name"
            ),
            "value": _text("Heatmap: numeric column that sets the cell color"),
            "highlight": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Names to make stand out while the rest fade to gray: "
                "bars (by x), lines (by color), scatter or box points (by label). Use "
                "exact values from the query.",
            },
            "reference": _text(
                "Dashed guide: average (mean of the rows drawn) or diagonal (scatter "
                "only, where x = y, e.g. goals vs xG)",
                enum=REFERENCES,
            ),
            "stacked": {
                "type": "boolean",
                "description": "Bar with color: stack the groups instead of putting "
                "them side by side, for parts of a whole",
            },
            "x_title": _text("Axis title for the x column, in plain words"),
            "y_title": _text("Axis title for the y column, in plain words"),
        },
        ["sql", "chart_type", "title", "x"],
    ),
]


@dataclass
class ToolCall:
    """One finished tool call, for the app to display and save."""

    name: str
    argument: str
    text: str
    is_error: bool = False
    result: QueryResult | None = None
    chart: dict | None = None  # ChartRequest fields, when a chart was drawn

    @classmethod
    def from_dict(cls, data: dict) -> "ToolCall":
        """The reverse of dataclasses.asdict, for saved chats."""
        result = data.get("result")
        return cls(**{**data, "result": QueryResult(**result) if result else None})


class Toolbox:
    """Runs tool calls and reports each one to `on_call`."""

    def __init__(
        self,
        warehouse: Warehouse,
        marts: dict[str, Mart],
        on_call: Callable[[ToolCall], None] = lambda call: None,
    ):
        self.warehouse = warehouse
        self.marts = marts
        self.on_call = on_call

    def run(self, name: str, arguments: dict) -> ToolCall:
        spec = next((s for s in TOOL_SPECS if s.name == name), None)
        main = spec.required[0] if spec else ""
        value = arguments.get(main)
        if spec is None:
            call = ToolCall(name, "", f"There is no tool named {name}.", True)
        elif not isinstance(value, str) or not value.strip():
            call = ToolCall(name, "", f"`{main}` must be a string.", True)
        elif name == "describe_table":
            call = self._describe(value)
        elif name == "make_chart":
            call = self._make_chart(value, arguments)
        else:
            call = self._run_sql(value)
        self.on_call(call)
        return call

    def _describe(self, table: str) -> ToolCall:
        # Models sometimes add a schema or quotes: nwsl_marts."fct_games"
        mart = self.marts.get(table.strip().split(".")[-1].strip('"`').lower())
        if mart is None:
            text = f"No table named {table}. Tables: {', '.join(self.marts)}"
            return ToolCall("describe_table", table, text, True)
        return ToolCall("describe_table", table, mart.details())

    def _run_sql(self, sql: str) -> ToolCall:
        try:
            result = self.warehouse.query(sql)
        except QueryError as e:
            return ToolCall("run_sql", sql, f"Query failed: {e}", True)
        return ToolCall("run_sql", sql, result.to_text(), result=result)

    def _make_chart(self, sql: str, arguments: dict) -> ToolCall:
        try:
            request = ChartRequest.from_arguments(arguments)
            result = self.warehouse.query(sql, max_rows=MAX_CHART_ROWS)
            build_chart(request, result)  # so the model hears about problems now
        except QueryError as e:
            return ToolCall("make_chart", sql, f"Query failed: {e}", True)
        except ChartError as e:
            return ToolCall("make_chart", sql, f"No chart was drawn: {e}", True)
        preview = QueryResult(result.columns, result.rows[:CHART_PREVIEW_ROWS], False)
        text = (
            f"The chart will be shown under your answer. It uses {len(result.rows)} "
            f"rows; the first {len(preview.rows)}:\n{preview.to_text()}"
        )
        return ToolCall("make_chart", sql, text, result=result, chart=asdict(request))
