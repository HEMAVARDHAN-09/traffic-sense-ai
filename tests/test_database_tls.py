import os
import ssl
import unittest
from unittest.mock import Mock, patch


class TLSSettings(unittest.TestCase):
    def test_connection_settings(self):
        import certifi
        from backend.database.store import connect
        client = Mock()
        with patch.dict('sys.modules', psycopg=client), patch.dict(
            os.environ, DATABASE_URL='postgresql://test:example@db.invalid/test?sslmode=require'
        ):
            connect()
        opts = client.connect.call_args.kwargs
        self.assertEqual(opts['sslmode'], 'verify-full')
        self.assertEqual(opts['sslrootcert'], certifi.where())
        ctx = ssl.create_default_context(cafile=opts['sslrootcert'])
        self.assertGreater(ctx.cert_store_stats()['x509_ca'], 0)
