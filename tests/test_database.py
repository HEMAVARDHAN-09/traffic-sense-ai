import json
import sqlite3
import unittest
from backend.database.setup import coverage, line
from backend.database.store import migrate, insert


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('PRAGMA foreign_keys=ON')
        migrate(self.db,False)
        key = ('1','2026-08-01 00:05:00','source_local','replay')
        self.data = dict(roads=[('1','test',None,'{}')],
            model_runs=[('m','hash','pilot','{}','raw')],
            model_roads=[('m','1',20.,0)],
            evaluations=[('m','test','Selected',15,1,1.,2.,None,-1.)],
            observations=[(*key,0.)],
            predictions=[('m',*key,15,0.,'slow')])

    def test_repeat(self):
        for _ in range(2):
            migrate(self.db,False)
            insert(self.db,self.data,False)
        for table in self.data:
            self.assertEqual(self.db.execute(f'SELECT count(*) FROM {table}').fetchone()[0],1)

    def test_conflict(self):
        insert(self.db,self.data,False)
        self.data['roads'][0] = ('1','changed',None,'{}')
        with self.assertRaises(ValueError):
            insert(self.db,self.data,False)

    def test_rollback(self):
        self.db.commit()
        self.data['predictions'][0] = (*self.data['predictions'][0][:5],17,0.,'slow')
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db:
                insert(self.db,self.data,False)
        self.assertEqual(self.db.execute('SELECT count(*) FROM roads').fetchone()[0],0)

    def test_foreign_key(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO model_roads VALUES ('missing','1',10,0)")

    def test_geometry(self):
        self.assertEqual(json.loads(line('40.5,-74 40.6,-73.9'))['coordinates'][0],[-74,40.5])
        with self.assertRaises(ValueError):
            line('20,2 40,3')

    def test_missing_road(self):
        rows = [dict(road='1',model='Selected',minutes=m,windows=10) for m in (15,30,60)]
        self.assertEqual(coverage(['1','2'],rows,10),{'1':10,'2':0})
        with self.assertRaises(ValueError):
            coverage(['1','2'],rows[:2],10)

    def test_migration_drift(self):
        self.db.execute("UPDATE schema_versions SET digest='changed'")
        with self.assertRaises(ValueError):
            migrate(self.db,False)
