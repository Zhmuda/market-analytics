import sqlite3
import unittest
from app import initialize, report


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        initialize(self.db)

    def test_totals(self):
        initialize(self.db)
        data = report(self.db, {})
        self.assertEqual(len(data['days']), 30)
        self.assertEqual(self.db.execute('SELECT count(*) FROM sales').fetchone()[0], 1440)
        parts = [report(self.db, {'market': m})['total'] for m in ('Ozon','Wildberries')]
        for key in ('qty','revenue','profit'):
            self.assertEqual(data['total'][key], sum(p[key] for p in parts))

    def test_loss(self):
        self.db.execute('DELETE FROM sales')
        self.db.execute("INSERT INTO sales VALUES ('2025-01-01','Ozon','HM-101',1,100,70,20,15,5)")
        total = report(self.db, {'start':'2025-01-01','end':'2025-01-01'})['total']
        self.assertEqual(total['profit'], -10)
        self.assertEqual(total['margin'], -10)

    def test_invalid(self):
        for params in ({'market':'unknown'}, {'start':'2026-01-02','end':'2026-01-01'}):
            with self.assertRaises(ValueError):
                report(self.db, params)
