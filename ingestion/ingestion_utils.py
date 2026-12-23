import os
from pathlib import Path
import logging

REPO_DIR = Path(__file__).resolve().parents[1]
DB_PATH = os.path.join(REPO_DIR, "data", "soccer_data.db")


def create_raw_file_path():
    #### first create our duckdb if it does not exist
    print(f"Setting up our data file structure")

    if REPO_DIR.name != "the_big_green":
        print(
            f"Expected the repo root to be named 'the_big_green'. Instead received: {REPO_DIR.name} "
        )

    # create the data folder if it doesn't exist
    os.makedirs(os.path.join(REPO_DIR, "data"), exist_ok=True)
    os.makedirs(os.path.join(REPO_DIR, "data", "raw"), exist_ok=True)
    print("Data File Structure Complete")


def raw_file_path_exists() -> bool:
    """
    Ensures the raw path of REPO_DIR/data/raw exists
    Returns false if not
    """

    raw_path = Path(os.path.join(REPO_DIR, "data", "raw"))
    return raw_path.exists() and raw_path.is_dir()
