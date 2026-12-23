"""Optional analytical replicas. No raw records leave the local pipeline."""

import csv, os, sys
from pipeline import WORK, SITE
from pathlib import Path


def replicate():
    import duckdb

    db = duckdb.connect()
    db.execute(
        "create table mart as select * from read_csv_auto(?)", [str(SITE / "mart.csv")]
    )
    parquet = WORK / "mart.parquet"
    parquet.unlink(missing_ok=True)
    db.table("mart").write_parquet(str(parquet))
    totals = db.execute(
        "select sum(paid_lines),sum(paid_cents) from read_parquet(?)", [str(parquet)]
    ).fetchone()
    with (SITE / "bridge.csv").open() as f:
        last = list(csv.DictReader(f))[-1]
    if totals != (int(last["paid_lines"]), int(last["closing_cents"])):
        raise ValueError("Parquet totals")
    print("DuckDB / Parquet", totals)
    if "--postgres" in sys.argv:
        import psycopg

        with psycopg.connect(os.environ["ETL_DSN"]) as pg:
            pg.execute(
                "create temp table etl_mart(period text,plan text,specialty text,lines bigint,cents bigint)"
            )
            with pg.cursor().copy("COPY etl_mart FROM STDIN") as stream:
                for row in db.execute("select * from mart").fetchall():
                    stream.write_row(row)
            if (
                pg.execute("select sum(lines),sum(cents) from etl_mart").fetchone()
                != totals
            ):
                raise ValueError("Postgres totals")
            print("PostgreSQL totals matched")
    db.close()


if __name__ == "__main__":
    replicate()
