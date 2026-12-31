"""Safe, read-only access to the marts for SQL written by a language model.

The marts are copied into an in-memory DuckDB and the file is closed again, so:
  - the model can only ever see the marts, and can't change the real database;
  - the app doesn't hold a lock that blocks dbt, ingestion or DBeaver.
"""

import datetime
import math
import os
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import duckdb

from chatbot.manifest import REPO_DIR, Mart

DEFAULT_DB_PATH = REPO_DIR / "data" / "soccer_data.db"
MAX_ROWS = 100
TIMEOUT_SECONDS = 20


class WarehouseError(Exception):
    """The marts couldn't be loaded. The message is written for the user."""


class QueryError(Exception):
    """A query was refused or failed. The message is written for the model."""


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    truncated: bool

    def to_text(self) -> str:
        """Pipe-separated table for the model to read."""
        if not self.rows:
            return "The query ran but returned no rows."
        lines = [" | ".join(self.columns)]
        lines += [" | ".join(_format(v) for v in row) for row in self.rows]
        if self.truncated:
            lines.append(
                f"(Only the first {len(self.rows)} rows are shown; there are more. "
                "Aggregate, filter or use LIMIT.)"
            )
        return "\n".join(lines)


def _format(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def _plain(value):
    """Keep to types JSON has, so results can be charted and saved with a chat."""
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return str(value)


def database_path() -> Path:
    """The dbt project's database; NWSL_DUCKDB_PATH overrides it, as in dbt."""
    return Path(os.environ.get("NWSL_DUCKDB_PATH", DEFAULT_DB_PATH))


class Warehouse:
    def __init__(self, marts: Iterable[Mart], path: Path | None = None):
        path = path or database_path()
        if not path.exists():
            raise WarehouseError(
                f"No database at {path}. Run the ingestion, then `uv run dbt build` "
                "from nwsl/."
            )
        # As config, because cursors (used for queries) don't inherit a plain SET.
        self._con = duckdb.connect(":memory:", config={"TimeZone": "UTC"})
        self._copy_marts(marts, path)
        # From here on, no files, network or extensions, and no way to undo that.
        self._con.execute("SET enable_external_access = false")
        self._con.execute("SET lock_configuration = true")

    def _copy_marts(self, marts: Iterable[Mart], path: Path) -> None:
        escaped = str(path).replace("'", "''")
        try:
            # The alias replaces the default name (soccer_data, from the file name).
            self._con.execute(f"ATTACH '{escaped}' AS source (READ_ONLY)")
        except duckdb.IOException as e:
            raise WarehouseError(
                "Can't open the database, probably because another program is using "
                "it. Disconnect it in DBeaver (or wait for dbt to finish), then try "
                f"again.\n\nDetails: {e}"
            ) from e
        try:
            for mart in marts:
                self._con.execute(
                    f'CREATE TABLE "{mart.name}" AS '
                    f'SELECT * FROM source."{mart.schema}"."{mart.name}"'
                )
        except duckdb.CatalogException as e:
            raise WarehouseError(
                "The dbt manifest lists a table the database doesn't have. Run "
                f"`uv run dbt build` from nwsl/.\n\nDetails: {e}"
            ) from e
        finally:
            self._con.execute("DETACH source")

    def query(self, sql: str, max_rows: int = MAX_ROWS) -> QueryResult:
        """Run one SELECT statement, with a row cap and a time limit."""
        cursor = self._con.cursor()
        timer = threading.Timer(TIMEOUT_SECONDS, cursor.interrupt)
        try:
            statements = cursor.extract_statements(sql)
            if len(statements) != 1:
                raise QueryError("Send exactly one SQL statement.")
            if statements[0].type != duckdb.StatementType.SELECT:
                raise QueryError("Only SELECT statements are allowed.")
            timer.start()
            cursor.execute(statements[0])
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchmany(max_rows + 1)
        except duckdb.InterruptException as e:
            raise QueryError(
                f"Stopped after {TIMEOUT_SECONDS} seconds. Simplify the query."
            ) from e
        except duckdb.Error as e:
            raise QueryError(str(e)) from e
        finally:
            timer.cancel()
            cursor.close()
        plain = [tuple(_plain(v) for v in row) for row in rows[:max_rows]]
        return QueryResult(columns, plain, len(rows) > max_rows)
