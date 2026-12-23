"""
Download American Soccer Analysis (ASA) data via the itscalledsoccer client.

Source: https://github.com/American-Soccer-Analysis/itscalledsoccer
API:    https://app.americansocceranalysis.com/api/v1/

"""

import json
import os
from pathlib import Path
from typing import Callable

import duckdb
import polars as pl
from itscalledsoccer.client import AmericanSoccerAnalysis

from ingestion_utils import (
    raw_file_path_exists,
    create_raw_file_path,
    REPO_DIR,
    DB_PATH,
)

ASA_SCHEMA = "asa"
ASA_RAW_DIR = Path(os.path.join(REPO_DIR, "data", "raw", "asa"))

LEAGUES = AmericanSoccerAnalysis.LEAGUES  # nwsl, mls, uslc, usl1, usls, nasl, mlsnp
SALARY_LEAGUES = ["mls"]  # only MLS salaries are public

# Default grain for the stats endpoints. With no split_by_* flags the API returns
# career totals, which isn't useful to store. Season x team is a good default;
# switch to split_by_games=True for game-level rows (many more API pages).
PLAYER_SPLITS = {"split_by_seasons": True, "split_by_teams": True}
TEAM_SPLITS = {"split_by_seasons": True}

# ---------------------------------------------------------------------------
# STATS TABLES: xG, xPass, goals added (g+), salaries, games
# (table name, client method, kwargs, leagues)
# Called one league at a time: the client's multi-league concat is strict and
# doesn't tag rows with their league, so we add `competition` ourselves.
# ---------------------------------------------------------------------------
ASA_STAT_TABLES: list[tuple[str, str, dict, list[str]]] = [
    # xG
    ("player_xgoals", "get_player_xgoals", PLAYER_SPLITS, LEAGUES),
    ("goalkeeper_xgoals", "get_goalkeeper_xgoals", PLAYER_SPLITS, LEAGUES),
    ("team_xgoals", "get_team_xgoals", TEAM_SPLITS, LEAGUES),
    ("game_xgoals", "get_game_xgoals", {}, LEAGUES),
    # xPass
    ("player_xpass", "get_player_xpass", PLAYER_SPLITS, LEAGUES),
    ("team_xpass", "get_team_xpass", TEAM_SPLITS, LEAGUES),
    # goals added (g+)
    ("player_goals_added", "get_player_goals_added", PLAYER_SPLITS, LEAGUES),
    ("goalkeeper_goals_added", "get_goalkeeper_goals_added", PLAYER_SPLITS, LEAGUES),
    ("team_goals_added", "get_team_goals_added", TEAM_SPLITS, LEAGUES),
    # salaries (MLS only)
    ("player_salaries", "get_player_salaries", {}, SALARY_LEAGUES),
    (
        "team_salaries",
        "get_team_salaries",
        {"split_by_teams": True, "split_by_seasons": True},
        SALARY_LEAGUES,
    ),
    # games / schedule
    ("games", "get_games", {}, LEAGUES),
]

# ---------------------------------------------------------------------------
# REFERENCE / ENTITY TABLES (lookup tables for ids -> names)
# These already return all leagues with a `competition` column.
# ---------------------------------------------------------------------------
ASA_ENTITY_TABLES: list[tuple[str, str]] = [
    ("players", "get_players"),
    ("teams", "get_teams"),
    ("stadia", "get_stadia"),
    ("managers", "get_managers"),
    ("referees", "get_referees"),
]


def _make_duckdb_safe(df: pl.DataFrame) -> pl.DataFrame:
    """The client stores any column whose JSON values have mixed Python types as
    pl.Object, which neither parquet, DuckDB nor pl.concat can handle.

    - all values numeric (usually int + float, e.g. 0 and 0.37) -> Float64
    - anything else (e.g. str + list)                            -> JSON string
    """
    object_cols = [name for name, dtype in df.schema.items() if dtype == pl.Object]
    if not object_cols:
        return df

    fixed = []
    for c in object_cols:
        values = df.get_column(c).to_list()
        non_null = [v for v in values if v is not None]
        if all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null
        ):
            fixed.append(
                pl.Series(
                    c,
                    [None if v is None else float(v) for v in values],
                    dtype=pl.Float64,
                )
            )
        else:
            fixed.append(
                pl.Series(
                    c,
                    [None if v is None else json.dumps(v, default=str) for v in values],
                    dtype=pl.String,
                )
            )
    return df.with_columns(fixed)


def _fetch_per_league(
    fetch: Callable[..., pl.DataFrame], leagues: list[str], **kwargs
) -> pl.DataFrame:
    frames = []
    for league in leagues:
        try:
            df = fetch(leagues=league, **kwargs)
        except Exception as e:  # some leagues lack some metrics
            print(f"  {league}: skipped ({type(e).__name__}: {e})")
            continue
        if df.is_empty():
            continue

        # clean per league BEFORE concat: an Object column here can't be
        # unified with the same column typed as f64 from another league
        df = _make_duckdb_safe(df)
        frames.append(df.with_columns(pl.lit(league).alias("competition")))
        print(f"  {league}: {df.height:,} rows")

    return pl.concat(frames, how="diagonal_relaxed") if frames else pl.DataFrame()


def _write_raw(table: str, df: pl.DataFrame) -> None:
    out = ASA_RAW_DIR / f"{table}.parquet"
    _make_duckdb_safe(df).write_parquet(out)
    print(f"Wrote {df.height:,} rows -> {out}")


def download_asa_data() -> Path:
    """Pull every ASA endpoint and write one parquet file per table.
    Returns the folder holding the parquet files."""
    os.makedirs(ASA_RAW_DIR, exist_ok=True)

    # lazy_load=True: don't fetch all entity tables in the constructor
    client = AmericanSoccerAnalysis(lazy_load=True, logging_level="WARNING")

    for table, method, kwargs, leagues in ASA_STAT_TABLES:
        print(f"Fetching {table}...")
        df = _fetch_per_league(getattr(client, method), leagues, **kwargs)
        if df.is_empty():
            print(f"Skipping {table}: no rows returned")
            continue
        _write_raw(table, df)

    for table, method in ASA_ENTITY_TABLES:
        print(f"Fetching {table}...")
        _write_raw(table, getattr(client, method)())

    return ASA_RAW_DIR


def load_asa_into_duckdb(asa_raw_dir: Path) -> None:
    files = sorted(asa_raw_dir.glob("*.parquet"))
    if not files:
        raise FileNotFoundError(
            f"No ASA parquet files found in {asa_raw_dir}. Exiting...."
        )

    con = duckdb.connect(DB_PATH)
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {ASA_SCHEMA}")

    for file in files:
        table = file.stem
        con.execute(f"""
            CREATE OR REPLACE TABLE {ASA_SCHEMA}.{table} AS
            SELECT *, current_timestamp AS _loaded_at
            FROM read_parquet('{file.as_posix()}')
            """)
        table_count = con.execute(
            f"SELECT COUNT(*) FROM {ASA_SCHEMA}.{table}"
        ).fetchone()[0]
        print(f"Finished creating {ASA_SCHEMA}.{table} with count: {table_count:,}")

    con.close()


def run_asa_download() -> None:
    asa_raw_dir = download_asa_data()
    load_asa_into_duckdb(asa_raw_dir=asa_raw_dir)


if __name__ == "__main__":
    if not raw_file_path_exists():
        print("File data structure does not exist. Creating")
        create_raw_file_path()

    run_asa_download()
