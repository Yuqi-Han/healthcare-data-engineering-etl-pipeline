"""Generate deterministic, fictional input files and upstream controls."""

import csv
import json
from datetime import date, timedelta

FIELDS = "line version member provider service cents".split()


def write(path, rows, delimiter=","):
    with path.open("w", newline="", encoding="utf8") as stream:
        csv.writer(stream, delimiter=delimiter, lineterminator="\n").writerows(rows)


def event(i):
    day = date(2026, 1 + (i - 1) // 4000, 1) + timedelta(days=i % 28)
    return [
        f"L{i:05}",
        1,
        f"M{i%3500:04}",
        f"P{i%61:02}",
        day.isoformat(),
        1200 + (i * 7919 % 85000),
    ]


def generate(folder):
    folder.mkdir(parents=True, exist_ok=True)
    plans = ["PPO", "HMO", "EPO"]
    coverage = [["member", "start", "stop", "plan"]]
    for i in range(3500):
        for offset, (start, end) in enumerate(
            [("2026-01-01", "2026-04-01"), ("2026-04-01", "2026-07-01")]
        ):
            coverage.append([f"M{i:04}", start, end, plans[(i + offset) % 3]])
    write(folder / "coverage.csv", coverage)
    providers = [
        dict(
            id=f"P{i:02}",
            specialty=["Primary care", "Imaging", "Therapy", "Lab", "Surgery"][i % 5],
        )
        for i in range(61)
    ]
    (folder / "providers.json").write_text(json.dumps(providers), encoding="utf8")
    for run in range(1, 7):
        base = (run - 1) * 4000
        rows = [event(base + i) for i in range(1, 4001)]
        rows.extend(rows[:30])
        if base:
            for i in range(base - 199, base + 1):
                old = event(i)
                new = old.copy()
                new[1] = 2
                new[-1] = 0 if i % 5 == 0 else old[-1] + 825
                rows.append(new)
                if i % 10 == 0:
                    rows.append(old)
        for col, value, n in [
            (2, "M9999", 9 + run),
            (3, "P99", 40 if run == 4 else 8),
            (4, "2025-11-15", 5),
            (5, -10, 4),
            (5, 37, 3),
        ]:
            for j in range(n):
                row = event(base + j + 1)
                if value != 37:
                    row[0] = f"X{run}{len(rows)}"
                row[col] = value
                rows.append(row)
        write(folder / f"{run}.psv", [FIELDS] + rows, "|")
        (folder / f"{run}.json").write_text(
            json.dumps(dict(count=len(rows), cents=sum(r[-1] for r in rows))),
            encoding="utf8",
        )
