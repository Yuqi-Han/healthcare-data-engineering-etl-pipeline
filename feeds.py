"""Deterministic synthetic sources. Raw values never belong in the site."""

from datetime import date, timedelta
from pathlib import Path
import csv, json, sqlite3
import xml.etree.ElementTree as ET
from fixtures import write, FIELDS

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "contracts.json").read_text())
SOURCES = CONFIG["sources"]
PLANS = ["PPO", "HMO", "EPO"]
MODES = {"quick": 120, "standard": 1200, "benchmark": 11200}


def day(n):
    return (date(2026, 1, 1) + timedelta(days=n - 1)).isoformat()


def base(i, size):
    return [
        f"L{i:07}",
        1,
        f"M{i%20000:05}",
        f"P{i%500:03}",
        day((i - 1) // size + 1),
        1200 + i * 7919 % 85000,
    ]


def generate(folder, mode="standard"):
    folder.mkdir(exist_ok=True, parents=True)
    size = MODES[mode]
    members = [SOURCES["members.csv"]]
    changes = []
    for i in range(20000):
        key = f"M{i:05}"
        members.append(
            [
                key,
                f"CANARY{i}",
                f"synthetic{i}@example.invalid",
                f"555-{i:05}",
                f"{1950+i%50}-05-01",
                f"{i:05}",
                PLANS[i % 3],
            ]
        )
        for offset, n in enumerate((31, 61), 1):
            changes.append(key + day(n) + PLANS[(i + offset) % 3])
    write(folder / "members.csv", members)
    (folder / "eligibility.fw").write_text(
        "\n".join(changes) + "\n", encoding="ascii", newline="\n"
    )
    labels = ["Imaging", "Lab", "Surgery", "Therapy", "Primary care"]
    providers = [dict(id=f"P{i:03}", specialty=labels[i % 5]) for i in range(500)]
    (folder / "providers.json").write_text(json.dumps(providers))
    ref = sqlite3.connect(folder / "reference.db")
    with ref:
        ref.execute(
            "create table if not exists services(code text primary key,label text unique)"
        )
        ref.executemany("replace into services values(?,?)", list(enumerate(labels)))
    ref.close()
    (folder / "approval.edi").write_text("APP*DQ-P99*P99*Lab*APPROVED~")
    for n in range(1, 91):
        prefix = (n - 1) * size
        rows = [base(prefix + i, size) for i in range(1, size + 1)]
        rows.extend(rows[:3])
        adjustments = ET.Element("changes")
        extra = []
        if n > 1:
            for i in range(prefix - 9, prefix + 1):
                row = base(i, size)
                row[1] = 2
                row[-1] = row[-1] + 825 if i % 5 else 0
                ET.SubElement(adjustments, "row", dict(zip(FIELDS, map(str, row))))
                extra.append(row)
        if n > 2:
            rows.append(base(prefix - size, size))
        if n <= 6:
            for j in range(40 if n == 4 else 8):
                rows.append(
                    [f"X{n:03}{j:04}", 1, "M00001", "P99", day(n), 40000 + j * 31]
                )
        for j, (col, v) in enumerate(
            [
                (2, "M99999"),
                (4, "2025-12-01"),
                (5, -20),
                (5, 0),
                (1, 0),
                (4, "2026-02-30"),
            ]
        ):
            row = base(prefix + 1, size)
            row[0] = f"X{n:03}{100+j:04}"
            row[col] = v
            rows.append(row)
        rows.append(rows[0][:-1] + [37])
        write(folder / f"{n}.psv", [FIELDS] + rows, "|")
        ET.ElementTree(adjustments).write(folder / f"{n}.xml")
        (folder / f"{n}.json").write_text(
            json.dumps(
                dict(
                    count=len(rows + extra),
                    cents=sum(r[-1] for r in rows + extra),
                    lag=95 if n % 17 == 0 else 12 + n % 11,
                )
            )
        )
    (folder / "mode").write_text(mode)


def read_batch(folder, n):
    raw = (folder / f"{n}.psv").read_bytes()
    xml = (folder / f"{n}.xml").read_bytes()
    manifest = (folder / f"{n}.json").read_bytes()
    ctrl = json.loads(manifest)
    reader = csv.reader(raw.decode().splitlines(), delimiter="|", strict=True)
    if next(reader, None) != SOURCES["claims.psv"] or FIELDS != SOURCES["claims.psv"]:
        raise ValueError("Schema drift")
    rows = list(reader)
    changes = ET.fromstring(xml)
    if changes.tag != "changes" or changes.attrib:
        raise ValueError("XML envelope")
    for node in changes:
        if (
            node.tag != "row"
            or list(node.attrib) != SOURCES["adjustments.xml"]
            or len(node)
        ):
            raise ValueError("XML schema")
        rows.append([node.attrib[k] for k in FIELDS])
    rows = [(k, int(v), m, p, d, int(c)) for k, v, m, p, d, c in rows]
    if (
        not rows
        or set(ctrl) != {"count", "cents", "lag"}
        or len(rows) != ctrl["count"]
        or sum(r[-1] for r in rows) != ctrl["cents"]
        or type(ctrl["lag"]) != int
        or ctrl["lag"] < 0
    ):
        raise ValueError("Delivery mismatch")
    return rows, ctrl, raw + b"\0" + xml + b"\0" + manifest
