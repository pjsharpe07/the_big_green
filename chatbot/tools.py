"""The two tools every model gets, whichever provider runs it."""

from collections.abc import Callable
from dataclasses import dataclass

from chatbot.manifest import Mart
from chatbot.warehouse import QueryError, QueryResult, Warehouse


@dataclass
class ToolSpec:
    name: str
    description: str
    argument: str  # each tool takes one string argument
    argument_description: str

    @property
    def schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                self.argument: {
                    "type": "string",
                    "description": self.argument_description,
                }
            },
            "required": [self.argument],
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


TOOL_SPECS = [
    ToolSpec(
        "describe_table",
        "Get the description of every column in one table, including units and "
        "caveats. Call this before querying a table for the first time.",
        "table",
        "Table name, e.g. fct_player_team_season",
    ),
    ToolSpec(
        "run_sql",
        "Run one read-only DuckDB SELECT statement against the NWSL tables and get "
        "the rows back.",
        "sql",
        "A single DuckDB SELECT statement",
    ),
]


@dataclass
class ToolCall:
    """One finished tool call, for the app to display."""

    name: str
    argument: str
    text: str
    is_error: bool = False
    result: QueryResult | None = None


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
        value = arguments.get(spec.argument) if spec else None
        if spec is None:
            call = ToolCall(name, "", f"There is no tool named {name}.", True)
        elif not isinstance(value, str) or not value.strip():
            call = ToolCall(name, "", f"`{spec.argument}` must be a string.", True)
        elif name == "describe_table":
            call = self._describe(value)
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
