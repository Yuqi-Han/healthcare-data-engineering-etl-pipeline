import tempfile
import unittest
from pathlib import Path
from fixtures import generate, event
from engine import classify, load, connect


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        generate(cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.db = connect(":memory:", self.folder)
        self.addCleanup(self.db.close)

    def run_file(self, n=1):
        return load(self.db, self.folder, n)

    def mutate(self, name, transform):
        path = self.folder / name
        raw = path.read_bytes()
        self.addCleanup(path.write_bytes, raw)
        path.write_bytes(transform(raw))

    def test_rollback_and_retry(self):
        with self.assertRaises(RuntimeError):
            load(self.db, self.folder, 1, 200)
        for t in ["fact", "batch", "journal"]:
            self.assertEqual(
                self.db.execute("select count(*) from " + t).fetchone()[0], 0
            )
        self.assertEqual(self.run_file(), "Committed")

    def test_replay(self):
        self.run_file()
        count = self.db.total_changes
        self.assertEqual(self.run_file(), "Skipped")
        self.assertEqual(count, self.db.total_changes)

    def test_changed_bytes(self):
        self.run_file()
        self.mutate("1.psv", lambda x: x.replace(b"P01", b"P02"))
        with self.assertRaisesRegex(ValueError, "Changed"):
            self.run_file()

    def test_batch_gap(self):
        with self.assertRaisesRegex(ValueError, "gap"):
            self.run_file(2)

    def test_unexpected_field(self):
        self.mutate("1.psv", lambda x: x.replace(b"line|", b"name|"))
        with self.assertRaisesRegex(ValueError, "fields"):
            self.run_file()

    def test_truncation(self):
        self.mutate("1.psv", lambda x: x[: x.rfind(b"\n", 0, -1)])
        with self.assertRaisesRegex(ValueError, "Control"):
            self.run_file()

    def test_cent_mismatch(self):
        self.mutate("1.psv", lambda x: x.replace(b"9119", b"9118", 1))
        with self.assertRaisesRegex(ValueError, "Control"):
            self.run_file()

    def test_overlap(self):
        self.mutate("coverage.csv", lambda x: x.replace(b"04-01,PPO", b"04-02,PPO"))
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            connect(":memory:", self.folder)

    def test_reference_drift(self):
        path = self.folder / "test.db"
        connect(path, self.folder).close()
        self.mutate("providers.json", lambda x: x.replace(b"Lab", b"Other"))
        with self.assertRaisesRegex(ValueError, "drift"):
            connect(path, self.folder)

    def test_no_resurrection(self):
        self.run_file()
        self.run_file(2)
        self.assertEqual(
            self.db.execute(
                "select version,cents from fact where line='L04000'"
            ).fetchone(),
            (2, 0),
        )
        self.assertEqual(classify(self.db, event(4000))[0], "Stale")

    def test_correction_delta(self):
        self.run_file()
        self.run_file(2)
        self.assertEqual(
            self.db.execute(
                "select sum(change_cents) from journal where outcome='Correct'"
            ).fetchone()[0],
            160 * 825,
        )

    def test_tampered_fact(self):
        self.run_file()
        with self.db:
            self.db.execute("update fact set cents=cents+1 where line='L00001'")
        with self.assertRaisesRegex(ValueError, "Warehouse"):
            self.run_file(2)


def case(column, value, expected):
    def test(self):
        row = event(1)
        row[column] = value
        result = classify(self.db, row)
        self.assertEqual(result[2] or result[1], expected)

    return test


for name, col, value, expected in [
    ("key", 0, "invalid", "Invalid key"),
    ("version", 1, 0, "Invalid key"),
    ("member", 2, "M9999", "Unknown member"),
    ("provider", 3, "P98", "Unknown provider"),
    ("date", 4, "2026-02-30", "Invalid date"),
    ("gap", 4, "2025-12-31", "Coverage gap"),
    ("end", 4, "2026-07-01", "Coverage gap"),
    ("start", 4, "2026-01-01", "2026-01-01"),
    ("before_switch", 4, "2026-03-31", "2026-01-01"),
    ("switch", 4, "2026-04-01", "2026-04-01"),
    ("negative", 5, -1, "Negative cents"),
    ("orphan", 5, 0, "Orphan reversal"),
]:
    setattr(Pipeline, "test_" + name, case(col, value, expected))
