"""
Tests for monthly purging behaviour and the monthly image-usage counter.

Run inside Docker:
    docker compose exec web pytest tests/test_purging_monthly.py -v
"""

import json
import sqlite3
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _insert_job(conn: sqlite3.Connection, batch_id: str, user_email: str,
                created_at: str, image_count: int, status: str = "completed") -> None:
    """Insert a job row with *image_count* generated images using the full schema."""
    images = json.dumps([{"path": f"/fake/img_{i}.jpg"} for i in range(image_count)])
    conn.execute(
        """INSERT INTO dashboard_jobs
           (batch_id, name, status, created_at, updated_at, progress, user_email,
            model_image_name, model_image_path, model_image_url,
            swatch_image_name, swatch_image_path, swatch_image_url,
            cad_design_name, cad_design_path, cad_design_url,
            instructions, quantity, timeout_minutes, generated_images)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (batch_id, "Test Batch", status, created_at, created_at, 0, user_email,
         "model.jpg", "/fake/model.jpg", "/uploads/model.jpg",
         "swatch.jpg", "/fake/swatch.jpg", "/uploads/swatch.jpg",
         "", "", "",
         "", 1, 4, images),
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def tmp_db(tmp_path: Path):
    """Return a path to a fresh dashboard_jobs SQLite DB (full schema via DashboardJobStorage)."""
    from src.web.dashboard_storage import DashboardJobStorage
    db_path = str(tmp_path / "dashboard_jobs.sqlite")
    DashboardJobStorage(db_path)  # creates full schema
    return db_path


@pytest.fixture()
def storage(tmp_db):
    """Return a DashboardJobStorage instance backed by a temp DB."""
    from src.web.dashboard_storage import DashboardJobStorage
    return DashboardJobStorage(tmp_db)


# ---------------------------------------------------------------------------
# 1. count_user_images_this_month — calendar boundary
# ---------------------------------------------------------------------------

class TestCountUserImagesThisMonth:
    def test_counts_only_current_month(self, storage, tmp_db):
        """Images from previous months must NOT be included."""
        with sqlite3.connect(tmp_db) as conn:
            _insert_job(conn, "job-1", "user@test.com", "2026-05-15T10:00:00", 3)  # last month
            _insert_job(conn, "job-2", "user@test.com", "2026-06-01T00:00:00", 5)  # this month start
            _insert_job(conn, "job-3", "user@test.com", "2026-06-22T12:00:00", 2)  # this month mid

        with patch("src.web.dashboard_storage.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 23, 9, 0, 0)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            count = storage.count_user_images_this_month("user@test.com")

        assert count == 7, f"Expected 7 (June only), got {count}"

    def test_zero_when_no_images_this_month(self, storage, tmp_db):
        with sqlite3.connect(tmp_db) as conn:
            _insert_job(conn, "job-old", "user@test.com", "2026-05-20T10:00:00", 10)

        with patch("src.web.dashboard_storage.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 1, 0, 0, 0)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            count = storage.count_user_images_this_month("user@test.com")

        assert count == 0

    def test_resets_on_first_of_month(self, storage, tmp_db):
        """Counter for May is non-zero; viewed on June 1 it must read 0."""
        with sqlite3.connect(tmp_db) as conn:
            _insert_job(conn, "job-may", "user@test.com", "2026-05-31T23:59:00", 8)

        with patch("src.web.dashboard_storage.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 1, 0, 0, 1)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            count = storage.count_user_images_this_month("user@test.com")

        assert count == 0, "Counter must reset to 0 on the 1st of a new month"

    def test_does_not_mix_users(self, storage, tmp_db):
        with sqlite3.connect(tmp_db) as conn:
            _insert_job(conn, "job-a", "alice@test.com", "2026-06-10T08:00:00", 4)
            _insert_job(conn, "job-b", "bob@test.com",   "2026-06-10T08:00:00", 9)

        with patch("src.web.dashboard_storage.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 23, 9, 0, 0)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            assert storage.count_user_images_this_month("alice@test.com") == 4
            assert storage.count_user_images_this_month("bob@test.com") == 9


# ---------------------------------------------------------------------------
# 2. get_stats — calendar month window
# ---------------------------------------------------------------------------

class TestGetStatsCalendarMonth:
    def test_this_month_uses_calendar_start(self, storage, tmp_db):
        """get_stats['this_month'] must count from the 1st, not rolling 30 days."""
        with sqlite3.connect(tmp_db) as conn:
            # 32 days ago — outside calendar month AND rolling 30d window
            _insert_job(conn, "job-old",  "u@t.com", "2026-05-22T10:00:00", 5)
            # 15 days ago — inside rolling 30d but OUTSIDE calendar June
            _insert_job(conn, "job-may",  "u@t.com", "2026-05-31T23:00:00", 3)
            # This calendar month
            _insert_job(conn, "job-june", "u@t.com", "2026-06-05T08:00:00", 6)

        with patch("src.web.dashboard_storage.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 23, 9, 0, 0)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            stats = storage.get_stats("u@t.com")

        # Rolling 30d would include the May-31 job (3 images) → total 9; calendar must be 6
        assert stats["this_month"] == 6, (
            f"Expected 6 (calendar June only), got {stats['this_month']}. "
            "Possible regression: still using rolling 30-day window."
        )


# ---------------------------------------------------------------------------
# 3. create_batch_with_atomic_limits — monthly enforcement
# ---------------------------------------------------------------------------

class TestMonthlyLimitEnforcement:
    def test_blocks_when_monthly_limit_reached(self, storage, tmp_db):
        """Batch creation must fail once this-month count hits the monthly cap."""
        from src.config_apply import CONFIG

        monthly_cap = CONFIG.MAX_TOTAL_IMAGES_PER_USER  # e.g. 100

        with sqlite3.connect(tmp_db) as conn:
            # Fill up to cap with images from this calendar month
            _insert_job(conn, "prior", "capped@test.com",
                        datetime(2026, 6, 1).isoformat(), monthly_cap)

        with patch("src.web.dashboard_storage.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 23, 9, 0, 0)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            with pytest.raises(ValueError, match="[Mm]onthly limit"):
                storage.create_batch_with_atomic_limits(
                    user_email="capped@test.com",
                    batch_image_count=1,
                    batch_id="new-batch",
                    name="Test",
                    model_image="/fake/model.jpg",
                    swatch_image="/fake/swatch.jpg",
                    instructions="",
                    quantity=1,
                )

    def test_allows_after_month_rolls_over(self, storage, tmp_db):
        """A user at their cap in May must be allowed to generate on June 1."""
        from src.config_apply import CONFIG

        monthly_cap = CONFIG.MAX_TOTAL_IMAGES_PER_USER

        with sqlite3.connect(tmp_db) as conn:
            # Previous month is fully capped
            _insert_job(conn, "may-jobs", "rollover@test.com",
                        "2026-05-31T23:00:00", monthly_cap)

        fake_image = {"name": "img.jpg", "path": "/fake/img.jpg", "url": "/uploads/img.jpg"}
        fake_cad = {"name": "cad.pdf", "path": "/fake/cad.pdf", "url": "/uploads/cad.pdf"}

        with patch("src.web.dashboard_storage.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 1, 0, 1, 0)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            # Should NOT raise — June counter starts at 0
            batch_id = storage.create_batch_with_atomic_limits(
                user_email="rollover@test.com",
                batch_image_count=1,
                batch_id="june-batch",
                name="June Test",
                model_image=fake_image,
                swatch_image=fake_image,
                cad_design=fake_cad,
                instructions="",
                quantity=1,
            )
        assert batch_id == "june-batch"


# ---------------------------------------------------------------------------
# 4. PurgingService._purge_loop — runs ONLY on 1st, never in between
# ---------------------------------------------------------------------------

class TestPurgingLoopSchedule:
    def _make_service(self, tmp_path: Path):
        """Return a PurgingService with _purge_old_data mocked out."""
        from src.core.purging_service import PurgingService

        svc = PurgingService.__new__(PurgingService)
        svc.logger = MagicMock()
        svc._running = False
        svc._thread = None
        svc._last_purge = None
        svc._purge_old_data = MagicMock()

        # Point persistence to a temp dir
        svc._last_purge_path = lambda: tmp_path / "purging_service_last_run.json"
        return svc

    def _run_one_tick(self, svc, fake_now: datetime) -> None:
        """Run a single iteration of _purge_loop, then stop."""
        svc._running = True
        original_sleep = time.sleep

        call_count = 0

        def fast_sleep(n):
            nonlocal call_count
            call_count += 1
            if call_count >= 2:
                svc._running = False  # stop after the inner loop starts

        with patch("src.core.purging_service.datetime") as mock_dt, \
             patch("src.core.purging_service.time.sleep", side_effect=fast_sleep):
            mock_dt.now.return_value = fake_now
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            svc._purge_loop()

    def test_purge_fires_on_first_of_month(self, tmp_path):
        svc = self._make_service(tmp_path)
        self._run_one_tick(svc, datetime(2026, 6, 1, 3, 0, 0))
        svc._purge_old_data.assert_called_once()

    def test_purge_does_not_fire_on_other_days(self, tmp_path):
        for day in [2, 10, 15, 28, 30]:
            svc = self._make_service(tmp_path)
            self._run_one_tick(svc, datetime(2026, 6, day, 3, 0, 0))
            svc._purge_old_data.assert_not_called(), f"Purge should not run on day {day}"

    def test_purge_does_not_fire_twice_same_month(self, tmp_path):
        """If it already ran on June 1, a restart on June 1 must not re-run it."""
        svc = self._make_service(tmp_path)
        # Simulate first run
        self._run_one_tick(svc, datetime(2026, 6, 1, 2, 0, 0))
        assert svc._purge_old_data.call_count == 1

        # Simulate restart later the same day — _last_purge should be loaded from disk
        svc2 = self._make_service(tmp_path)
        svc2._last_purge = svc._last_purge  # mimic _load_last_purge restoring from file

        self._run_one_tick(svc2, datetime(2026, 6, 1, 6, 0, 0))
        svc2._purge_old_data.assert_not_called()

    def test_purge_fires_again_next_month(self, tmp_path):
        svc = self._make_service(tmp_path)
        # June 1 run
        self._run_one_tick(svc, datetime(2026, 6, 1, 2, 0, 0))
        assert svc._purge_old_data.call_count == 1

        # July 1 — fresh tick (same service, _last_purge set to June)
        self._run_one_tick(svc, datetime(2026, 7, 1, 2, 0, 0))
        assert svc._purge_old_data.call_count == 2


# ---------------------------------------------------------------------------
# 5. Persistence: _save_last_purge / _load_last_purge survive restart
# ---------------------------------------------------------------------------

class TestLastPurgePersistence:
    def test_save_and_load_roundtrip(self, tmp_path):
        from src.core.purging_service import PurgingService

        svc = PurgingService.__new__(PurgingService)
        svc.logger = MagicMock()
        svc._last_purge_path = lambda: tmp_path / "purging_service_last_run.json"

        ts = datetime(2026, 6, 1, 2, 30, 0)
        svc._save_last_purge(ts)

        assert (tmp_path / "purging_service_last_run.json").exists()

        loaded = svc._load_last_purge()
        assert loaded == ts

    def test_load_returns_none_when_file_missing(self, tmp_path):
        from src.core.purging_service import PurgingService

        svc = PurgingService.__new__(PurgingService)
        svc.logger = MagicMock()
        svc._last_purge_path = lambda: tmp_path / "no_such_file.json"

        assert svc._load_last_purge() is None

    def test_load_handles_corrupt_file_gracefully(self, tmp_path):
        from src.core.purging_service import PurgingService

        corrupt = tmp_path / "purging_service_last_run.json"
        corrupt.write_text("not valid json{{{{")

        svc = PurgingService.__new__(PurgingService)
        svc.logger = MagicMock()
        svc._last_purge_path = lambda: corrupt

        # Must return None without raising — corrupt file is logged via module logger
        with patch("src.core.purging_service.logging") as mock_logging:
            mock_logger = MagicMock()
            mock_logging.getLogger.return_value = mock_logger
            result = svc._load_last_purge()

        assert result is None
        mock_logger.warning.assert_called_once()
