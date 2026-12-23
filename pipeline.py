"""Restartable local simulation. One writer. Only the generator owns work/."""

import argparse, csv, hashlib, json, re, sqlite3, time, shutil
from contextlib import closing
from datetime import date
from engine import sql, load
from feeds import ROOT, day, generate, read_batch, MODES, PLANS, SOURCES

WORK = ROOT / "work"
SITE = ROOT / "docs"
DB = WORK / "demo.db"
FEED = WORK / "input"


def token(key):
    if not re.fullmatch("M[0-9]{5}", key):
        raise ValueError("Member contract")
    # Synthetic surrogate only. No real identifiers supported.
    return "T" + hashlib.sha256(("fixture-v2/" + key).encode()).hexdigest()[:16]


def change(db, key, start, plan):
    if plan not in PLANS or date.fromisoformat(start).isoformat() != start:
        raise ValueError("Plan history")
    row = db.execute(
        "select start,stop,plan from coverage where member=? and start<=? and stop>?",
        (key, start, start),
    ).fetchone()
    if not row:
        raise ValueError("No coverage predecessor")
    if row[2] == plan:
        return
    if row[0] == start:
        raise ValueError("Conflicting effective date")
    db.execute(
        "update coverage set stop=? where member=? and start=?", (start, key, row[0])
    )
    db.execute("insert into coverage values(?,?,?,?)", (key, start, row[1], plan))
    db.execute(
        "update fact set start=? where member=? and service>=? and service<?",
        (start, key, start, row[1]),
    )


def initialize(db, folder):
    db.executescript(sql("schema"))
    db.execute("create index if not exists fact_asof on fact(member,service)")
    refs = ["members.csv", "providers.json", "reference.db", "eligibility.fw", "mode"]
    digests = {k: hashlib.sha256((folder / k).read_bytes()).hexdigest() for k in refs}
    existing = dict(db.execute("select * from registry"))
    if existing:
        if existing != digests:
            raise ValueError("Reference snapshot changed")
        return
    with db:
        db.executemany("insert into registry values(?,?)", digests.items())
        db.executemany("insert into dim_plan values(?)", [(p,) for p in PLANS])
        db.executemany(
            "insert into dim_date values(?,?)",
            [(day(n), day(n)[:7]) for n in range(1, 92)],
        )
        with closing(sqlite3.connect(folder / "reference.db")) as ref:
            if [r[1] for r in ref.execute("pragma table_info(services)")] != SOURCES[
                "reference.db"
            ]:
                raise ValueError("SQL contract")
            db.executemany(
                "insert into dim_service values(?,?)",
                ref.execute("select * from services"),
            )
        labels = {r[0] for r in db.execute("select label from dim_service")}
        if labels != {"Imaging", "Lab", "Surgery", "Therapy", "Primary care"}:
            raise ValueError("Service vocabulary")
        for p in json.loads((folder / "providers.json").read_text()):
            if (
                sorted(p) != SOURCES["providers.json"]
                or not re.fullmatch("P[0-9]{3}", p["id"])
                or p["specialty"] not in labels
            ):
                raise ValueError("Provider contract")
            db.execute("insert into provider values(?,?)", (p["id"], p["specialty"]))
        with (folder / "members.csv").open(encoding="utf8") as f:
            source = csv.reader(f)
            if next(source) != SOURCES["members.csv"]:
                raise ValueError("Sensitive schema drift")
            for key, name, email, phone, birth, zipcode, plan in source:
                k = token(key)
                if not re.fullmatch("[0-9]{5}", zipcode) or plan not in PLANS:
                    raise ValueError("Member values")
                decade = (2026 - date.fromisoformat(birth).year) // 10 * 10
                db.execute(
                    "insert into dim_member values(?,?,?)",
                    (k, str(decade) + "s", zipcode[:2]),
                )
                db.execute(
                    "insert into coverage values(?,'2026-01-01','9999-12-31',?)",
                    (k, plan),
                )
        for row in (folder / "eligibility.fw").read_text().splitlines():
            if len(row) != 19:
                raise ValueError("Eligibility width")
            change(db, token(row[:6]), row[6:16], row[16:])


def delivery(db, folder, n):
    if n == 91:
        approval = (folder / "approval.edi").read_bytes()
        if approval != b"APP*DQ-P99*P99*Lab*APPROVED~":
            raise ValueError("Approval required")
        rows = db.execute(
            """select line,version+1,member,provider,service,cents from journal
            where outcome='Hold' and provider='P99' and reason='Unknown provider' order by run,seq"""
        ).fetchall()
        if len(rows) != 80:
            raise ValueError("Unexpected ticket scope")
        return (
            rows,
            dict(cents=sum(r[-1] for r in rows), lag=0, day=day(n)),
            approval + json.dumps(rows).encode(),
        )
    rows, ctrl, raw = read_batch(folder, n)
    ctrl["day"] = day(n)
    return [(k, v, token(m), p, d, c) for k, v, m, p, d, c in rows], ctrl, raw


def record(db, i, action):
    with db:
        db.execute(
            """insert or ignore into drill select ?,?,(select count(*) from batch),
            (select count(*) from journal),count(*),coalesce(sum(cents),0) from fact""",
            (i, action),
        )


def execute(db, folder, n, fault=None):
    with db:
        uid = db.execute(
            "insert into attempt(run,status) values(?,'Running')", (n,)
        ).lastrowid
    t = time.perf_counter()
    try:
        result = load(db, folder, n, fault, delivery(db, folder, n))
    except Exception as exc:
        with db:
            db.execute(
                "update attempt set status='Failed',detail=? where id=?",
                (type(exc).__name__, uid),
            )
        raise
    with db:
        db.execute(
            "update attempt set status=?,elapsed_ms=? where id=?",
            (result, round(1000 * (time.perf_counter() - t)), uid),
        )
    return result


def run(db, folder, stop=91):
    initialize(db, folder)
    with db:
        db.execute("update attempt set status='Interrupted' where status='Running'")
    for n in range(1, stop + 1):
        if n == 4 and not db.execute("select 1 from batch where run=4").fetchone():
            record(db, 1, "Before B004")
            try:
                execute(db, folder, n, 50)
            except RuntimeError as exc:
                if str(exc) != "Injected interruption":
                    raise
            else:
                raise ValueError("Drill failed")
            record(db, 2, "Rollback after 50 events")
        for retry in range(3):
            try:
                execute(db, folder, n)
                break
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc) or retry == 2:
                    raise
                time.sleep(0.25 * (retry + 1))
        if n == 4:
            record(db, 3, "Retry B004")
            if execute(db, folder, n) != "Skipped":
                raise ValueError("Replay changed data")
            record(db, 4, "Replay B004")
    return db.execute("select count(*) from batch").fetchone()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--mode", choices=MODES, default="standard")
    parser.add_argument("--stop-after", type=int, default=91)
    parser.add_argument("--work", type=lambda s: ROOT / "work" / s, default=None)
    args = parser.parse_args()
    work = args.work or WORK
    folder = work / "input"
    dbfile = work / "demo.db"
    if not 1 <= args.stop_after <= 91:
        parser.error("Expected batch 1..91")
    if not args.resume:
        generate(folder, args.mode)
        dbfile.unlink(missing_ok=True)
    elif not folder.exists():
        parser.error("Missing generated input")
    with closing(sqlite3.connect(dbfile)) as db:
        committed = run(db, folder, args.stop_after)
        print("Committed batches", committed)
        if committed == 91:
            from reports import publish

            publish(
                db,
                folder,
                (
                    SITE
                    if work == WORK and (folder / "mode").read_text() == "standard"
                    else work / "preview"
                ),
            )
            print("Validated and published")


if __name__ == "__main__":
    main()
