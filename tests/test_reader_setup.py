from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock,patch
from backend.api import access

OWNER='postgresql://neondb_owner:unit@db.neon.tech/neondb'
OLD='postgresql://traffic_api:unit@db.neon.tech/neondb'


class ReaderSetupTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'reader.dpapi'
        self.path.write_text(OLD)
        self.conn=MagicMock()
        self.conn.__enter__.return_value=self.conn
        self.conn.execute.return_value.fetchone.return_value=None
        for item in (patch.object(access,'connect',return_value=self.conn),
                     patch.object(access,'protect',side_effect=lambda v,*args:v),
                     patch.object(access,'grant'),patch.object(access,'verify_login')):
            item.start()
            self.addCleanup(item.stop)

    def test_commit_failure_preserves_old(self):
        self.conn.__exit__.side_effect=RuntimeError('commit failed')
        with self.assertRaises(RuntimeError):
            access.provision(OWNER,self.path)
        self.assertEqual(self.path.read_text(),OLD)
        access.verify_login.assert_not_called()

    def test_repair(self):
        access.provision(OWNER,self.path)
        self.assertNotEqual(self.path.read_text(),OLD)
        access.verify_login.assert_called_once()
        self.assertFalse(self.path.with_suffix('.pending').exists())

    def test_resume(self):
        access.verify_login.side_effect=RuntimeError('login delayed')
        with self.assertRaises(RuntimeError):
            access.provision(OWNER,self.path)
        self.assertEqual(self.path.read_text(),OLD)
        self.conn.execute.return_value.fetchone.return_value=(1,)
        access.verify_login.side_effect=None
        access.provision(OWNER,self.path)
        access.grant.assert_called_once()
        self.assertNotEqual(self.path.read_text(),OLD)

    def test_existing(self):
        self.conn.execute.return_value.fetchone.return_value=(1,)
        access.provision(OWNER,self.path)
        access.grant.assert_not_called()
        self.assertEqual(self.path.read_text(),OLD)
