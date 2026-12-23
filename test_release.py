"""Contract mutations, SCD boundaries, privacy and a true restart in another process."""

import json, sqlite3, subprocess, sys, tempfile, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from pipeline import change, token, ROOT, delivery, execute, initialize, run
from feeds import generate, read_batch, day
from reports import screen, query, gate, publish
from engine import sql


class V2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(
            dir=ROOT / "work" if (ROOT / "work").exists() else ROOT
        )
        cls.folder = Path(cls.tmp.name) / "input"
        generate(cls.folder, "quick")
        cls.db = sqlite3.connect(":memory:")
        run(cls.db, cls.folder, 3)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.tmp.cleanup()

    def mutate(self, key, fn):
        path = self.folder / key
        data = path.read_bytes()
        self.addCleanup(path.write_bytes, data)
        path.write_bytes(fn(data))

    def test_history_backfill(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.db.backup(db)
            key = token("M00001")
            change(db, key, day(2), "EPO")
            self.assertEqual(
                db.execute(
                    "select stop from coverage where member=? and start=?",
                    (key, day(1)),
                ).fetchone()[0],
                day(2),
            )

    def test_update_existing_facts(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.db.backup(db)
            change(db, token("M00121"), day(2), "EPO")
            self.assertEqual(
                db.execute("select start from fact where line='L0000121'").fetchone()[
                    0
                ],
                day(2),
            )

    def test_conflict(self):
        with self.assertRaises(ValueError):
            change(self.db, token("M00001"), day(1), "PPO")

    def test_surrogates(self):
        self.assertEqual(len(set(token(f"M{i:05}") for i in range(20000))), 20000)

    def test_reference_guard(self):
        self.mutate("members.csv", lambda b: b + b"\n")
        with self.assertRaises(ValueError):
            initialize(self.db, self.folder)

    def test_no_approval(self):
        self.mutate("approval.edi", lambda b: b.replace(b"APPROVED", b"DENIED"))
        with self.assertRaises(ValueError):
            delivery(self.db, self.folder, 91)

    def test_missing_delivery(self):
        with self.assertRaises(FileNotFoundError):
            read_batch(self.folder, 92)

    def test_changed_run(self):
        self.mutate("1.json", lambda b: b + b" ")
        with self.assertRaisesRegex(ValueError, "Changed"):
            execute(self.db, self.folder, 1)

    def test_extra_export(self):
        with self.assertRaises(ValueError):
            screen({"unapproved": []})

    def test_unknown_field(self):
        with patch("reports.json.loads", return_value={"tiny": ["id"]}):
            with self.assertRaises(ValueError):
                screen({"tiny": [{"name": "Jane"}]})

    def test_last_good_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d) / "docs"
            site.mkdir()
            with self.assertRaises(ValueError):
                publish(self.db, self.folder, site)
            self.assertTrue(site.exists())

    def test_real_resume(self):
        with tempfile.TemporaryDirectory() as d:
            cmd = [sys.executable, str(ROOT / "pipeline.py"), "--work", d]
            subprocess.run(cmd + ["--mode", "quick", "--stop-after", "3"], check=True)
            for i in range(2):
                subprocess.run(cmd + ["--resume"], check=True)
                with closing(sqlite3.connect(Path(d) / "demo.db")) as db:
                    self.assertEqual(
                        db.execute("select count(*) from drill").fetchone()[0], 4
                    )
                    self.assertEqual(
                        db.execute("select count(*) from receipt").fetchone()[0], 91
                    )
                    self.assertEqual(
                        db.execute("select count(*) from dead_letter").fetchone()[0],
                        630,
                    )
                report = (Path(d) / "preview/recovery.csv").read_bytes()
                if i:
                    self.assertEqual(report, before)
                before = report


def invalid(value):
    def test(self):
        with patch("reports.json.loads", return_value={"scan": ["value"]}):
            with self.assertRaises(ValueError):
                screen({"scan": [dict(value=value)]})

    return test


for i, value in enumerate(
    [
        "CANARY2",
        "555-00012",
        "a@example.invalid",
        "M12345",
        token("M00001"),
        "=2+3",
        "+SUM(A1)",
        "@x",
        "-1",
        "<html>",
        "x\ny",
        "\tname",
    ]
):
    setattr(V2, f"test_block_export_{i}", invalid(value))


def corrupt(file, fn):
    def test(self):
        self.mutate(file, fn)
        with self.assertRaises(ValueError):
            read_batch(self.folder, 2)

    return test


for i, (file, fn) in enumerate(
    [
        ("psv", lambda b: b.replace(b"line", b"email", 1)),
        ("psv", lambda b: b.splitlines()[0]),
        ("psv", lambda b: b.replace(b"|1|", b"|a|", 1)),
        ("psv", lambda b: b + b"bad"),
        ("json", lambda b: b"{}"),
        ("json", lambda b: b.replace(b"lag", b"other")),
        ("json", lambda b: b.replace(b'"lag": ', b'"lag": -')),
        ("xml", lambda b: b.replace(b"changes", b"bad")),
        ("xml", lambda b: b.replace(b"row", b"bad")),
        ("xml", lambda b: b.replace(b"provider", b"phone")),
        ("xml", lambda b: b"<changes />"),
        ("xml", lambda b: b.replace(b'cents="', b'cents="1', 1)),
    ]
):
    setattr(V2, f"test_contract_{i}", corrupt("2." + file, fn))


def invalid_key(key):
    def test(self):
        with self.assertRaises(ValueError):
            token(key)

    return test


for i, key in enumerate(["", "M1", "X12345", "M999999", "12345"]):
    setattr(V2, f"test_invalid_key_{i}", invalid_key(key))
