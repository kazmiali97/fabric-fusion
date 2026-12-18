# SQLite FD Leak Fix Report

**Date:** 2026-06-30  
**Branch:** develop  
**Total instances fixed:** 68 across 8 files

---

## Background

Python's `sqlite3.Connection` used as a context manager (`with conn:`) only commits or rolls back the transaction — it does **not** close the connection. Each unclosed connection holds a file descriptor (FD) until the garbage collector runs. Under sustained load (e.g. the queue worker polling every ~2 seconds), leaked FDs accumulate until the OS limit of 1024 is exhausted, causing `sqlite3.OperationalError: unable to open database file` and a full app outage. See `fabric-fusion-web-incident-report.md` for the full post-mortem.

---

## Pattern A — `closing()` wrap (24 fixes)

Added `from contextlib import closing` and wrapped all direct `sqlite3.connect()` calls so the connection is closed immediately on block exit regardless of exceptions.

```python
# Before — connection leaked until GC
with sqlite3.connect(self.db_path) as conn:
    ...

# After — connection closed deterministically
with closing(sqlite3.connect(self.db_path)) as conn:
    ...
```

| File | Lines fixed | Count |
|------|-------------|-------|
| `src/web/dashboard_storage.py` | 37, 152, 176, 185, 235, 254, 270, 310, 374, 403, 416, 430, 454, 620, 630, 641, 649, 680 | 18 |
| `src/core/purging_service.py` | 231, 311, 397, 487, 687 | 5 |
| `src/web/batch_manager.py` | 596 | 1 |

---

## Pattern B — `_get_db()` converted to `@contextmanager` (44 call sites fixed via 5 method changes)

These files had a `_get_db()` helper that returned a bare `sqlite3.Connection`. Every caller used `with self._get_db() as conn:` — which invoked the connection's own `__enter__`/`__exit__` (transaction-only), leaving the connection unclosed.

Each `_get_db()` was rewritten as a proper `@contextmanager` that commits on success, rolls back on exception, and always closes the connection. All call sites (`with self._get_db() as conn:`) required no changes.

```python
# Before — returns a bare connection; caller's `with conn:` only manages transactions
def _get_db(self) -> sqlite3.Connection:
    conn = sqlite3.connect(self.db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

# After — commits, rolls back on exception, always closes
@contextmanager
def _get_db(self):
    conn = sqlite3.connect(self.db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
```

| File | `_get_db()` line | Call sites fixed | Count |
|------|-----------------|------------------|-------|
| `src/web/tags_manager.py` | 98 | 112, 143, 156, 168, 180, 218, 237, 272, 301, 322, 400 | 11 |
| `src/web/models_manager.py` | 90 | 119, 159, 171, 228, 266, 286, 316, 336, 347 | 9 |
| `src/web/swatch_cad_manager.py` | 104 | 147, 192, 204, 261, 299, 319, 350, 370, 381 | 9 |
| `src/web/instructions_manager.py` | 79 | 93, 117, 129, 147, 189, 209, 224, 244 | 8 |
| `src/web/user_manager.py` | 116 | 126, 240, 255, 269, 278, 303, 339 | 7 |

---

## Not changed (already safe)

| File | Reason |
|------|--------|
| `src/core/database.py` | Intentional connection pool — connections are returned to pool or explicitly closed via `_return_connection()` |
| `src/web/batch_job_history_storage.py` | All 3 connections use `try/finally: conn.close()` |

---

## Summary

| | Incident report | Actual (this fix) |
|--|----------------|-------------------|
| Files affected | 3 | **8** |
| Leaking call sites | 24 | **68** |

The incident report only identified Pattern A. Pattern B (the `_get_db()` indirection in the manager files) carries the same bug and would have caused the same crash — just more slowly, as those paths are called on user interaction rather than every 2 seconds by the queue worker.
