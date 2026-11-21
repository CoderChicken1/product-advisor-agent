"""Test khoi dong API - bo qua khi chua cai phu thuoc."""

import unittest

try:
    from fastapi.testclient import TestClient

    from app.main import app
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@unittest.skipUnless(HAS_FASTAPI, "chưa cài fastapi")
class TestRoot(unittest.TestCase):
    def test_root(self):
        with TestClient(app) as client:
            res = client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["service"], "product-advisor-agent")


if __name__ == "__main__":
    unittest.main()
