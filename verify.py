"""Check every projected byte or workbook cell against a fresh database projection."""

import json, tempfile, sqlite3, sys
from contextlib import closing
from pathlib import Path
from openpyxl import load_workbook
from pipeline import SITE, DB, FEED
from reports import reports, render, require


def cells(path):
    book = load_workbook(path, read_only=True)
    try:
        return {s.title: list(s.values) for s in book}
    finally:
        book.close()


def verify(site=SITE):
    with closing(sqlite3.connect(DB)) as db, tempfile.TemporaryDirectory() as tmp:
        expected = Path(tmp)
        data = reports(db, FEED)
        render(data, expected)
        require(
            {x.name for x in site.iterdir()} == {x.name for x in expected.iterdir()},
            "Unexpected files",
        )
        for f in expected.iterdir():
            other = site / f.name
            if f.suffix == ".xlsx":
                require(cells(f) == cells(other), "Workbook cells")
            else:
                require(other.read_bytes() == f.read_bytes(), f.name)
        print(
            "All manifests, line versions, effective plans, reports and workbook cells verified."
        )


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else SITE)
