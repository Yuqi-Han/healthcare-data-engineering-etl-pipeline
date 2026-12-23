"""Approved report projection and deterministic release checks."""

import csv, json, re, shutil, tempfile, sqlite3, hashlib
from datetime import datetime
from pathlib import Path
from feeds import ROOT, MODES, day, CONFIG, PLANS, base, read_batch
from engine import sql
from fixtures import write


def query(db, statement, args=()):
    cursor = db.execute(statement, args)
    keys = [x[0] for x in cursor.description]
    return [dict(zip(keys, r)) for r in cursor]


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def gate(db, folder):
    require(db.execute("pragma integrity_check").fetchone() == ("ok",), "Integrity")
    require(not db.execute("pragma foreign_key_check").fetchall(), "Foreign keys")
    require(
        db.execute(sql("check")).fetchone() == (0,), "Independent SQL reconstruction"
    )
    require(
        db.execute("select count(*) from dim_member").fetchone()[0] == 20000,
        "Member count",
    )
    require(
        db.execute("select count(*) from coverage").fetchone()[0] == 60000, "SCD rows"
    )
    require(
        not db.execute(
            """select 1 from (select stop,lead(start) over(partition by member order by start) nxt
      from coverage) where stop<>coalesce(nxt,'9999-12-31')"""
        ).fetchone(),
        "SCD gap",
    )
    size = MODES[(folder / "mode").read_text()]
    require(
        db.execute("select count(*) from fact").fetchone()[0] == 90 * size + 80,
        "Fact count",
    )
    from pipeline import token, delivery

    tokens = [token(f"M{i:05}") for i in range(20000)]
    require(
        set(tokens) == {r[0] for r in db.execute("select member from dim_member")},
        "Token coverage",
    )
    rows = db.execute(
        """select line,version,cents,plan,member,provider,service from fact join coverage using(member,start)
        where line like 'L%' order by line"""
    )
    count = 0
    for i, (key, v, c, plan, m, p, d) in enumerate(rows, 1):
        k, _, _, expected_provider, expected_day, amount = base(i, size)
        revised = i <= size * 89 and (i - 1) % size >= size - 10
        require(
            (key, v, c, m, p, d)
            == (
                k,
                1 + revised,
                0 if revised and i % 5 == 0 else amount + 825 * revised,
                tokens[i % 20000],
                expected_provider,
                expected_day,
            ),
            "Line oracle",
        )
        require(
            plan == PLANS[(i % 20000 + (i - 1) // (30 * size)) % 3], "As-of mismatch"
        )
        count += 1
    require(count == size * 90, "Oracle count")
    for n, fp, events, cents in db.execute(
        "select run,fingerprint,event_count,source_cents from batch"
    ):
        rows, ctrl, raw = delivery(db, folder, n)
        require(
            hashlib.sha256(raw).hexdigest() == fp
            and (len(rows), ctrl["cents"]) == (events, cents),
            "Manifest drift",
        )
    require(
        db.execute("select count(*) from dead_letter").fetchone()[0] == 630,
        "Outstanding holds",
    )
    require(
        db.execute("select count(*) from ticket where status='Closed'").fetchone()[0]
        == 1,
        "Closure",
    )


def reports(db, folder):
    gate(db, folder)
    bridge = query(db, sql("bridge"))
    require(len(bridge) == 91, "Incomplete")
    for i, r in enumerate(bridge):
        require(
            r["opening_cents"] == (bridge[i - 1]["closing_cents"] if i else 0)
            and r["variance_cents"] == 0,
            "Bridge",
        )
        require(
            r["events"]
            == sum(
                r[k]
                for k in "inserted corrected reversed duplicates stale held".split()
            ),
            "Counts",
        )
    mart = query(db, sql("mart"))
    for k, v in [("paid_cents", "closing_cents"), ("paid_lines", "paid_lines")]:
        require(sum(x[k] for x in mart) == bridge[-1][v], "Mart")
    recovery = query(db, "select * from drill order by step")
    a, b, c, d = [list(x.values())[2:] for x in recovery]
    require(a == b and c == d and a != c and a[0] == 3 and c[0] == 4, "Resume evidence")
    holds = query(
        db,
        """select run,reason,count(*) events,sum(cents) submitted_cents,min(seq) example_seq
        from journal where outcome='Hold' group by 1,2 order by 1,2""",
    )
    issues = []
    for i, row in enumerate(holds):
        reason = row["reason"]
        if reason == "Unknown provider":
            continue
        owner = (
            "Enrollment" if reason in ("Coverage gap", "Unknown member") else "Claims"
        )
        hours = (91 - row["run"]) * 24
        issues.append(
            dict(
                issue=f"DQ-{i+1:04}",
                run=row["run"],
                reason=reason,
                events=row["events"],
                owner=owner,
                severity=(
                    "High"
                    if reason in ("Negative cents", "Conflicting version")
                    else "Medium"
                ),
                status="Assigned",
                hours=hours,
                sla="Overdue" if hours > CONFIG["incident_hours"] else "Within",
            )
        )
    repaired = query(
        db,
        """select j.run,count(*) events,sum(j.cents) submitted_cents,sum(f.cents) verified_cents
        from journal j join fact f using(line) where j.reason='Unknown provider' and f.run=91 and f.version=j.version+1
        group by j.run order by j.run""",
    )
    require(
        sum(r["events"] for r in repaired) == 80
        and all(r["submitted_cents"] == r["verified_cents"] for r in repaired),
        "Remediation",
    )
    issues.insert(
        0,
        dict(
            issue="DQ-P99",
            run=91,
            reason="Unknown provider",
            events=80,
            owner="Directory",
            severity="High",
            status="Closed",
            hours=10,
            sla="Within" if CONFIG["incident_hours"] >= 10 else "Overdue",
        ),
    )
    privacy = [
        dict(control=label, checked=amount, result="Pass")
        for label, amount in [
            ("Member surrogates", 20000),
            ("Effective periods", 60000),
            ("Fact joins", bridge[-1]["paid_lines"]),
            ("Input manifests", 91),
            ("Closed incident rows", 80),
        ]
    ]
    size = MODES[(folder / "mode").read_text()]
    samples = [f"L{i:07}" for i in [1, size - 1, size, 30 * size, 30 * size + 1]] + [
        "X0040000"
    ]
    trace = query(
        db,
        """select run,seq,line,version,service,cents,outcome,change_cents from journal
    where line in (?,?,?,?,?,?) order by line,run,seq""",
        samples,
    )
    data = dict(
        bridge=bridge,
        operations=query(
            db, sql("operations"), (CONFIG["arrival_minutes"], CONFIG["spike_ratio"])
        ),
        holds=holds,
        privacy=privacy,
        incidents=issues,
        remediation=query(db, "select * from ticket order by phase"),
        reprocessing=repaired,
        mart=mart,
        trace=trace,
        recovery=recovery,
        controls=query(
            db,
            "select run,event_count,source_cents,fingerprint from batch order by run",
        ),
    )
    data["sla"] = [
        dict(
            owner=o,
            issues=len(g),
            overdue=sum(x["sla"] == "Overdue" for x in g),
            closed=sum(x["status"] == "Closed" for x in g),
        )
        for o in ("Directory", "Claims", "Enrollment")
        for g in [[x for x in issues if x["owner"] == o]]
    ]
    data["sources"] = [
        dict(source=k, fields=len(v), version=CONFIG["version"])
        for k, v in CONFIG["sources"].items()
    ]
    return data


def screen(data):
    allowed = json.loads((ROOT / "exports.json").read_text())
    require(set(data) == set(allowed), "Unknown report")
    for k, rows in data.items():
        require(rows, "Missing report")
        for r in rows:
            require(list(r) == allowed[k], "Unapproved field")
            for key, v in r.items():
                if isinstance(v, str):
                    require(
                        not re.search(
                            r"CANARY|@|555-|\bM\d{5}|T[0-9a-f]{16}|^[\s=+@-]|[<>\r\n]",
                            v,
                            re.I,
                        ),
                        "Unsafe export",
                    )
                    if key == "line":
                        require(re.fullmatch("[LX][0-9]{7}", v), "Unexpected key")


def workbook(data, path):
    import xlsxwriter

    with xlsxwriter.Workbook(
        str(path), {"strings_to_urls": False, "strings_to_formulas": False}
    ) as book:
        book.set_properties({"created": datetime(2026, 1, 1)})
        title = book.add_format(
            dict(
                bold=True,
                font_size=14,
                font_color="white",
                bg_color="#142E49",
                valign="vcenter",
            )
        )
        num = book.add_format({"num_format": "#,##0;[Red](#,##0);0"})
        summary = [
            dict(measure=k, value=v)
            for k, v in [
                (
                    "Delivered events including repairs",
                    sum(x["events"] for x in data["bridge"]),
                ),
                ("Closing balance in cents", data["bridge"][-1]["closing_cents"]),
                (
                    "Open events",
                    sum(
                        x["events"]
                        for x in data["incidents"]
                        if x["status"] != "Closed"
                    ),
                ),
                ("Revalidated events", sum(x["events"] for x in data["reprocessing"])),
            ]
        ]
        dictionary = [
            dict(
                report=k,
                field=f,
                unit=(
                    "USD cents"
                    if f.endswith("cents")
                    else (
                        "Batch ID"
                        if f == "run"
                        else "Elapsed hours" if f == "hours" else "See operating guide"
                    )
                ),
            )
            for k, rows in data.items()
            for f in rows[0]
        ]
        for k, rows in {"Summary": summary, **data, "Dictionary": dictionary}.items():
            sheet = book.add_worksheet(k.title())
            sheet.hide_gridlines(2)
            sheet.set_tab_color("#007C75")
            cols = list(rows[0])
            sheet.merge_range(
                0,
                0,
                0,
                max(3, len(cols) - 1),
                "HEALTHCARE ETL    /    " + k.upper() + "    •    SYNTHETIC V2",
                title,
            )
            sheet.set_row(0, 32)
            sheet.write(
                1, 0, "Snapshot  •  all monetary fields in cents  •  see RUNBOOK.md"
            )
            sheet.freeze_panes(4, 1)
            sheet.add_table(
                3,
                0,
                len(rows) + 3,
                len(cols) - 1,
                {
                    "style": "Table Style Medium 2",
                    "columns": [{"header": c} for c in cols],
                },
            )
            for j, c in enumerate(cols):
                sheet.set_column(
                    j, j, max(15, len(c) + 6, max(len(str(r[c])) for r in rows) + 3)
                )
                for i, r in enumerate(rows, 4):
                    sheet.write(
                        i,
                        j,
                        r[c],
                        num if isinstance(r[c], int) and c != "run" else None,
                    )
            if "variance_cents" in cols:
                j = cols.index("variance_cents")
                sheet.conditional_format(
                    4,
                    j,
                    len(rows) + 3,
                    j,
                    {
                        "type": "cell",
                        "criteria": "!=",
                        "value": 0,
                        "format": book.add_format({"bg_color": "#FFD1C8"}),
                    },
                )


def render(data, path):
    screen(data)
    for name, rows in data.items():
        write(
            path / (name + ".csv"), [list(rows[0])] + [list(r.values()) for r in rows]
        )
    workbook(data, path / "audit.xlsx")
    html = (ROOT / "template.html").read_text(encoding="utf8")
    (path / "index.html").write_bytes(
        html.replace("__DATA__", json.dumps(data, separators=(",", ":"))).encode()
    )


def publish(db, folder, target):
    data = reports(db, folder)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir()
        render(data, stage)
        backup = Path(tmp) / "old"
        if target.exists():
            target.rename(backup)
        try:
            stage.rename(target)
        except OSError:
            if backup.exists():
                backup.rename(target)
            raise
