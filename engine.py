"""One atomic SQLite transaction per ordered file. Money is integer cents."""

import csv
import hashlib
import json
import re
import sqlite3
from datetime import date
from pathlib import Path
from fixtures import FIELDS


def sql(name):
    return (Path(__file__).parent / "sql" / f"{name}.sql").read_text(encoding="utf8")


def connect(path, folder):
    db = sqlite3.connect(path)
    try:
        initialize(db, folder)
    except BaseException:
        db.close()
        raise
    return db


def initialize(db, folder):
    db.executescript(sql("schema"))
    with (folder / "coverage.csv").open(encoding="utf8") as stream:
        rows = list(csv.reader(stream))
    providers = json.loads((folder / "providers.json").read_text(encoding="utf8"))
    if rows.pop(0) != ["member", "start", "stop", "plan"] or not rows or not providers:
        raise ValueError("Missing reference data or invalid header")
    pairs = [(p["id"], p["specialty"]) for p in providers]
    with db:
        if db.execute("select count(*) from coverage").fetchone()[0]:
            if (
                sorted(map(tuple, rows))
                != db.execute("select * from coverage order by 1,2").fetchall()
                or sorted(pairs)
                != db.execute("select * from provider order by 1").fetchall()
            ):
                raise ValueError("Reference drift requires a separate rebuild")
        else:
            for _, start, stop, _ in rows:
                date.fromisoformat(start)
                date.fromisoformat(stop)
            db.executemany("insert into coverage values(?,?,?,?)", rows)
            db.executemany("insert into provider values(?,?)", pairs)
            if db.execute("""select 1 from coverage a join coverage b using(member)
                             where a.start<b.start and a.stop>b.start""").fetchone():
                raise ValueError("Overlapping coverage")


def classify(db, row):
    line, version, member, provider, service, cents = row
    if not re.fullmatch("[LX][0-9]{5,7}", line) or version < 1:
        return "Hold", "Invalid key", None, 0
    if cents < 0:
        return "Hold", "Negative cents", None, 0
    try:
        if date.fromisoformat(service).isoformat() != service:
            raise ValueError
    except ValueError:
        return "Hold", "Invalid date", None, 0
    if not db.execute("select 1 from provider where id=?", (provider,)).fetchone():
        return "Hold", "Unknown provider", None, 0
    match = db.execute(
        """select start from coverage where member=? and start<=? and stop>?""",
        (member, service, service),
    ).fetchone()
    if not match:
        known = db.execute(
            "select 1 from coverage where member=?", (member,)
        ).fetchone()
        return "Hold", "Coverage gap" if known else "Unknown member", None, 0
    old = db.execute(
        "select version,member,provider,service,cents from fact where line=?", (line,)
    ).fetchone()
    if old and version < old[0]:
        return "Stale", "Older version", None, 0
    if old and version == old[0]:
        if old == tuple(row[1:]):
            return "Duplicate", "Identical version", None, 0
        return "Hold", "Conflicting version", None, 0
    if not old and not cents:
        return "Hold", "Orphan reversal", None, 0
    action = "Insert" if not old else ("Correct" if cents else "Reverse")
    return action, "Accepted", match[0], cents - (old[-1] if old else 0)


def load(db, folder, run, fail_after=None, delivery=None):
    if delivery:
        rows, control, raw = delivery
        gross = control["cents"]
        digest = hashlib.sha256(raw).hexdigest()
    else:
        raw = (folder / f"{run}.psv").read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        control = json.loads((folder / f"{run}.json").read_text(encoding="utf8"))
        data = csv.reader(raw.decode("utf8").splitlines(), delimiter="|", strict=True)
        if next(data, None) != FIELDS:
            raise ValueError("Unexpected fields")
        rows = [(k, int(v), m, p, d, int(c)) for k, v, m, p, d, c in data]
        gross = sum(r[-1] for r in rows)
        if not rows or control != dict(count=len(rows), cents=gross):
            raise ValueError("Control mismatch")
    with db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute(
            "select fingerprint from batch where run=?", (run,)
        ).fetchone()
        if prior:
            if prior[0] != digest:
                raise ValueError("Changed file under same run ID")
            return "Skipped"
        last, opening = db.execute(
            "select run,closing from batch order by run desc limit 1"
        ).fetchone() or (0, 0)
        if run != last + 1:
            raise ValueError("Batch gap")
        if delivery:
            db.execute("insert into receipt values(?,?)", (run, control["lag"]))
            if run == 91:
                db.execute("insert into provider values('P99','Lab')")
        delta = late = 0
        for seq, row in enumerate(rows, 1):
            action, reason, start, change = classify(db, row)
            db.execute(
                "insert into journal values(?,?,?,?,?,?,?,?,?,?,?)",
                (run, seq, *row, action, reason, change),
            )
            if start:
                k, v, m, p, d, c = row
                db.execute(
                    """insert into fact values(?,?,?,?,?,?,?,?,?)
                  on conflict(line) do update set version=excluded.version,
                  member=excluded.member,start=excluded.start,provider=excluded.provider,
                  service=excluded.service,cents=excluded.cents,run=excluded.run,seq=excluded.seq
                  where excluded.version>fact.version""",
                    (k, v, m, start, p, d, c, run, seq),
                )
                delta += change
                late += (
                    int(d < control["day"])
                    if delivery
                    else int(d[:7] < f"2026-{run:02}")
                )
            if seq == fail_after:
                raise RuntimeError("Injected interruption")
        closing, active = db.execute(
            "select coalesce(sum(cents),0),count(*) from fact where cents>0"
        ).fetchone()
        if opening + delta != closing or (
            (not delivery or run >= 90) and db.execute(sql("check")).fetchone()[0]
        ):
            raise ValueError("Warehouse mismatch")
        if delivery and run == 91:
            if (
                delta != gross
                or db.execute(
                    "select count(*) from dead_letter where reason='Unknown provider'"
                ).fetchone()[0]
            ):
                raise ValueError("Failed revalidation")
            for phase, (status, hours, evidence) in enumerate(
                [
                    ("Detected", 0, "P99 missing"),
                    ("Assigned", 1, "Directory team"),
                    ("Investigating", 3, "Reference omission"),
                    ("Remediated", 8, "Approved Lab mapping"),
                    ("Revalidated", 9, "All replacements matched"),
                    ("Closed", 10, "Balanced B091"),
                ],
                1,
            ):
                db.execute(
                    "insert into ticket values('DQ-P99',?,?,?,'Directory',?)",
                    (phase, status, hours, evidence),
                )
        db.execute(
            "insert into batch values(?,?,?,?,?,?,?,?,?)",
            (run, digest, len(rows), gross, opening, delta, closing, active, late),
        )
    return "Committed"
