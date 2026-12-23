"""Optional Turso / libSQL HTTP adapter (Hrana v2 pipeline) using httpx.

Activated only when TURSO_DATABASE_URL is set. When unset, Commerce continues
to use local sqlite3 unchanged. Zero extra runtime dependencies required.
"""
from __future__ import annotations

import base64
import os
import sqlite3
import threading
import httpx

_INTEGRITY_MARKERS = (
    "SQLITE_CONSTRAINT",
    "UNIQUE constraint",
    "FOREIGN KEY constraint",
    "NOT NULL constraint",
    "CHECK constraint",
    "PRIMARY KEY",
)

_client_lock = threading.Lock()
_shared_client: httpx.Client | None = None


def normalize_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://"):]
    return url


def is_configured() -> bool:
    return bool(os.getenv("TURSO_DATABASE_URL", "").strip())


def _get_client() -> httpx.Client:
    global _shared_client
    with _client_lock:
        if _shared_client is None or _shared_client.is_closed:
            _shared_client = httpx.Client(timeout=15.0)
        return _shared_client


def _encode_arg(value) -> dict:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"type": "blob", "base64": base64.b64encode(bytes(value)).decode("ascii")}
    return {"type": "text", "value": str(value)}


def _decode_val(cell: dict):
    t = cell.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(cell["value"])
    if t == "float":
        return float(cell["value"])
    if t == "text":
        return cell["value"]
    if t == "blob":
        return base64.b64decode(cell["base64"])
    return cell.get("value")


def _split_sql(script: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(script)
    while i < n:
        ch = script[i]
        nxt = script[i + 1] if i + 1 < n else ""
        if not in_single and not in_double and ch == "-" and nxt == "-":
            while i < n and script[i] != "\n":
                i += 1
            continue
        if ch == "'" and not in_double:
            buf.append(ch)
            if in_single and nxt == "'":
                buf.append(nxt)
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single:
            buf.append(ch)
            in_double = not in_double
        elif ch == ";" and not in_single and not in_double:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _raise_hrana_error(err: dict) -> None:
    msg = err.get("message") or str(err)
    code = err.get("code") or ""
    combined = f"{code}: {msg}" if code else msg
    if any(marker in combined for marker in _INTEGRITY_MARKERS):
        raise sqlite3.IntegrityError(msg)
    raise sqlite3.OperationalError(msg)


class TursoRow:
    """Row wrapper matching the subset of sqlite3.Row used by this app."""

    __slots__ = ("_cols", "_index", "_values")

    def __init__(self, cols: list[str], values: tuple, index: dict[str, int]):
        self._cols = cols
        self._values = values
        self._index = index

    def keys(self) -> list[str]:
        return list(self._cols)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        if key in self._index:
            return self._values[self._index[key]]
        raise IndexError(f"No item with that key: {key!r}")

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __repr__(self) -> str:
        return f"TursoRow({dict(zip(self._cols, self._values))!r})"


class TursoCursor:
    def __init__(self, rows: list[TursoRow], rowcount: int = 0, lastrowid=None):
        self._rows = rows
        self._pos = 0
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self):
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self):
        rows = self._rows[self._pos:]
        self._pos = len(self._rows)
        return rows

    def __iter__(self):
        return iter(self.fetchall())


class TursoConnection:
    """Minimal sqlite3-compatible connection backed by Turso Hrana v2 HTTP."""

    def __init__(self, url: str, token: str = "", client: httpx.Client | None = None):
        self.url = normalize_url(url)
        self.endpoint = f"{self.url}/v2/pipeline"
        self.token = token
        self._client = client or _get_client()
        self.row_factory = None
        self._baton: str | None = None
        self._in_tx = False
        self._closed = False

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _pipeline(self, requests: list[dict], *, close_stream: bool = False) -> list[dict]:
        payload: dict = {"requests": requests}
        if self._baton:
            payload["baton"] = self._baton
        if close_stream:
            payload["requests"] = [*requests, {"type": "close"}]
        try:
            resp = self._client.post(self.endpoint, json=payload, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            raise sqlite3.OperationalError(f"Turso request failed: {exc}") from exc
        if close_stream:
            self._baton = None
        elif data.get("baton"):
            self._baton = data["baton"]
        results = data.get("results", [])
        for item in results:
            if item.get("type") == "error":
                _raise_hrana_error(item.get("error") or {})
        return results

    def _cursor_from_result(self, result: dict) -> TursoCursor:
        body = (result.get("response") or {}).get("result") or {}
        cols = [c.get("name") or f"col{i}" for i, c in enumerate(body.get("cols") or [])]
        index = {name: i for i, name in enumerate(cols)}
        rows: list[TursoRow] = []
        for raw_row in body.get("rows") or []:
            vals = tuple(_decode_val(cell) for cell in raw_row)
            rows.append(TursoRow(cols, vals, index))
        raw_id = body.get("last_insert_rowid")
        lastrowid = int(raw_id) if raw_id is not None else None
        return TursoCursor(rows, rowcount=int(body.get("affected_row_count") or 0), lastrowid=lastrowid)

    def execute(self, sql: str, params=()) -> TursoCursor:
        normalized = sql.strip().rstrip(";").strip()
        upper = normalized.upper()
        if upper.startswith("PRAGMA JOURNAL_MODE"):
            return TursoCursor([])
        if upper.startswith("BEGIN"):
            self._in_tx = True
        stmt: dict = {"sql": normalized}
        if params:
            stmt["args"] = [_encode_arg(p) for p in params]
        results = self._pipeline([{"type": "execute", "stmt": stmt}])
        return self._cursor_from_result(results[0]) if results else TursoCursor([])

    def executescript(self, script: str) -> None:
        stmts = [
            {"type": "execute", "stmt": {"sql": s}}
            for s in _split_sql(script)
            if not s.upper().startswith("PRAGMA JOURNAL_MODE")
        ]
        if stmts:
            self._pipeline(stmts)

    def commit(self) -> None:
        if self._in_tx and not self._closed:
            self._in_tx = False
            self._pipeline([{"type": "execute", "stmt": {"sql": "COMMIT"}}])

    def rollback(self) -> None:
        if self._in_tx and not self._closed:
            self._in_tx = False
            try:
                self._pipeline([{"type": "execute", "stmt": {"sql": "ROLLBACK"}}])
            except sqlite3.Error:
                pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._baton:
            try:
                self._pipeline([], close_stream=True)
            except sqlite3.Error:
                self._baton = None


def connect() -> TursoConnection:
    url = os.getenv("TURSO_DATABASE_URL", "").strip()
    token = os.getenv("TURSO_AUTH_TOKEN", "").strip()
    if not url:
        raise sqlite3.OperationalError("TURSO_DATABASE_URL is not configured")
    return TursoConnection(url, token)
