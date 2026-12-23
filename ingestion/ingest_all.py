import os
from ingestion_utils import (
    create_raw_file_path,
    raw_file_path_exists
)

from ingest_statsbomb import run_statsbomb_download
from ingest_asa import run_asa_download


def ingest_all():
    """
    The big one. Ingest everything here
    """

    ### create our raw file path if it does not exist
    if not raw_file_path_exists():
        print("File data structure does not exist. Creating")
        create_raw_file_path()

    #### statsbomb
    # run_statsbomb_download()

    #### asa
    run_asa_download()
    

    




if __name__ == "__main__":
    ingest_all()