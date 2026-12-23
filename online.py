"""Public GET checks only, with limited retries for Pages propagation."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
import time, os

BASE = "https://yuqi-han.github.io/healthcare-data-engineering-etl-pipeline/"


def check(path):
    for retry in range(6):
        try:
            with urlopen(
                BASE + path.name + "?release=" + os.getenv("GITHUB_SHA", "v2"),
                timeout=25,
            ) as r:
                if r.read() != path.read_bytes():
                    raise ValueError(path.name)
            print("OK", path.name)
            return
        except (OSError, ValueError):
            if retry == 5:
                raise
            time.sleep(5)


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(check, Path("docs").iterdir()))
