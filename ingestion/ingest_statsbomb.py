"""
Download the StatsBomb open data.

Source: https://github.com/hudl/open-data
Terms: if you publish or share anything based on this data, credit StatsBomb
as the data source and use their logo (see the repo README).
"""

from ingestion_utils import (
    raw_file_path_exists,
    create_raw_file_path,
    REPO_DIR,
    DB_PATH,
)
import subprocess
from pathlib import Path
import shutil
import os
import duckdb
import time

SB_REPO_URL = "https://github.com/hudl/open-data.git"
BRANCH = "master"
SB_SCHEMA = "statsbomb"

# (table name, glob relative to the repo's data/ folder, one whether to load in batches)
# Per-match tables have thousands of files, so they're loaded in batches and get
# a match_id column from the file name. The other two are tiny, so one query is fine.

SB_TABLES = [
    ("competitions", "competitions.json", False),
    ("matches", "matches/*/*.json", False),
    ("lineups", "lineups/*.json", True),
    ("events", "events/*.json", True),
    ("three_sixty", "three-sixty/*.json", False),
]


def _execute_git_command(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True)


def download_statsbomb_git_repo() -> Path:
    """Clone the open-data repo, or update it if already cloned.

    Safe to run repeatedly: the first run does a shallow clone (latest
    snapshot only, no history); later runs fetch and fast-forward to the
    newest commit, so only changed files are touched.

    Returns the path to the repo's data/ folder.
    """

    if shutil.which("git") is None:
        raise RuntimeError("git is required to download the StatsBomb data.")

    target_dir = os.path.join(REPO_DIR, "data", "raw", "statsbomb")

    ### if we already have a clone, then do a fetch depth of 1
    ### otherwise shallow clone it
    if Path(os.path.join(target_dir, ".git")).exists():
        print(f"Updating existing clone at {target_dir}")
        _execute_git_command("fetch", "--depth", "1", "origin", BRANCH, cwd=target_dir)
        # This folder is a read-only mirror, so a hard reset is safe.
        _execute_git_command("reset", "--hard", "FETCH_HEAD", cwd=target_dir)

    else:
        print(f"Cloning {SB_REPO_URL} into {target_dir} (this can take a while...)")
        _execute_git_command(
            "clone", "--depth", "1", "--branch", BRANCH, SB_REPO_URL, str(target_dir)
        )

    sb_data_dir = os.path.join(target_dir, "data")
    event_files = [
        file
        for file in os.listdir(os.path.join(sb_data_dir, "events"))
        if file.endswith(".json")
    ]
    lineup_files = [
        file
        for file in os.listdir(os.path.join(sb_data_dir, "lineups"))
        if file.endswith(".json")
    ]
    three_sixty_files = [
        file
        for file in os.listdir(os.path.join(sb_data_dir, "three-sixty"))
        if file.endswith(".json")
    ]
    print(
        f"Done. We have {len(event_files):,} event files, {len(lineup_files):,} lineup files, {len(three_sixty_files):,} '360' files",
    )
    return Path(sb_data_dir)


def load_statsbomb_into_duckdb(sb_data_dir: Path):

    if not (sb_data_dir / "competitions.json").exists():
        raise FileNotFoundError(
            f"No StatsBomb data found in {sb_data_dir}. Exiting...."
        )

    con = duckdb.connect(DB_PATH)

    con.execute(
        "SET preserve_insertion_order = false"
    )  # lowers memory use on big loads
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {SB_SCHEMA}")

    for table, pattern, per_match in SB_TABLES:
        files = sorted(sb_data_dir.glob(pattern))
        if not files:
            print(f"Skipping {table}: no files match {pattern}")
            continue

        if per_match:
            print(f"Beginning to load {table} with {len(files):,} files in batches...")
            # load_json_in_batches(
            #     con, f"{SB_SCHEMA}.{table}", files, match_id_from_filename=True
            # )
        else:
            con.execute(f"""
                CREATE OR REPLACE TABLE {SB_SCHEMA}.{table} AS
                SELECT *, filename
                FROM read_json(
                    '{(sb_data_dir / pattern).as_posix()}',
                    format = 'array',
                    sample_size = -1,
                    maximum_sample_files = -1
                )
                """)

            table_count = con.execute(
                f"SELECT COUNT(*) FROM {SB_SCHEMA}.{table}"
            ).fetchone()[0]
            print(f"Finished creating {SB_SCHEMA}.{table} with count: {table_count:,} ")

    con.close()


def run_statsbomb_download() -> None:
    sb_data_dir = download_statsbomb_git_repo()
    # Next step: load data_dir/*.json into the `statsbomb` schema in DuckDB.
    load_statsbomb_into_duckdb(sb_data_dir=sb_data_dir)


if __name__ == "__main__":

    ### create our raw file path if it does not exist
    if not raw_file_path_exists():
        print("File data structure does not exist. Creating")
        create_raw_file_path()

    run_statsbomb_download()
