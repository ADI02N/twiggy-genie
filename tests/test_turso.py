import json
import sqlite3
import unittest
import httpx
from app import turso


def _mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


class TestTursoAdapter(unittest.TestCase):
    def test_normalize_url_and_split_sql(self):
        self.assertEqual(turso.normalize_url("libsql://my-db.turso.io/"), "https://my-db.turso.io")
        self.assertEqual(turso.normalize_url("https://my-db.turso.io"), "https://my-db.turso.io")
        stmts = turso._split_sql("""
            -- comment line; ignored
            PRAGMA journal_mode=WAL;
            CREATE TABLE t(a TEXT DEFAULT 'x;y');
            INSERT INTO t VALUES ('a''b;c');
        """)
        self.assertEqual(len(stmts), 3)
        self.assertIn("DEFAULT 'x;y'", stmts[1])
        self.assertIn("'a''b;c'", stmts[2])

    def test_turso_connection_row_access_and_transactions(self):
        seen = []

        def handler(request: httpx.Request):
            body = json.loads(request.content.decode("utf-8"))
            seen.append((request.headers.get("authorization"), body))
            results = []
            for req in body["requests"]:
                if req["type"] == "close":
                    results.append({"type": "ok", "response": {"type": "close"}})
                elif req["stmt"]["sql"].startswith("SELECT"):
                    results.append({
                        "type": "ok",
                        "response": {
                            "type": "execute",
                            "result": {
                                "cols": [{"name": "id"}, {"name": "score"}, {"name": "note"}],
                                "rows": [[
                                    {"type": "integer", "value": "7"},
                                    {"type": "float", "value": 4.5},
                                    {"type": "text", "value": "veg"},
                                ]],
                                "affected_row_count": 0,
                            },
                        },
                    })
                else:
                    results.append({
                        "type": "ok",
                        "response": {
                            "type": "execute",
                            "result": {"cols": [], "rows": [], "affected_row_count": 1},
                        },
                    })
            return httpx.Response(200, json={"baton": "b-1", "results": results})

        conn = turso.TursoConnection("libsql://demo.turso.io", "tok-123", client=_mock_client(handler))
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT id, score, note FROM users WHERE id=?", (7,)).fetchone()
        self.assertEqual(row["id"], 7)
        self.assertEqual(row[0], 7)
        self.assertEqual(row["score"], 4.5)
        self.assertEqual(dict(row), {"id": 7, "score": 4.5, "note": "veg"})
        conn.commit()
        conn.close()

        self.assertEqual(seen[0][0], "Bearer tok-123")
        self.assertEqual(seen[1][1]["baton"], "b-1")
        self.assertEqual(seen[-1][1]["requests"][-1]["type"], "close")

    def test_turso_maps_unique_constraint_to_integrity_error(self):
        def handler(request: httpx.Request):
            return httpx.Response(200, json={
                "results": [{
                    "type": "error",
                    "error": {"code": "SQLITE_CONSTRAINT", "message": "UNIQUE constraint failed: users.email"},
                }]
            })

        conn = turso.TursoConnection("https://demo.turso.io", "tok", client=_mock_client(handler))
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO users VALUES (?)", ("dup@example.com",))
        conn.close()


if __name__ == "__main__":
    unittest.main()
