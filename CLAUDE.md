# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AcmeApparel Fabric Fusion — a Flask web app that uses AI image models to "dress" a fashion model image in a fabric swatch pattern. Users upload a model photo and a swatch photo, the app calls an external image provider (Segmind or Gemini), and returns generated images for review/download. Built for internal use by Acme Apparel staff.

## Common Commands

### Run the app (development)
```bash
python run_web_app.py            # Flask app on http://localhost:35469
python kill_port.py 35469        # Free the port if a stale process holds it
```
`run_web_app.py` also starts the queue worker, purging service, and APScheduler as background threads in the same process — there is no separate worker.

### Run the app (Docker)
```bash
docker compose up --build        # Local dev
docker compose -f docker-compose.dokploy.yml up -d   # Dokploy production
```

### CLI image generation
```bash
./generate.sh model.jpg swatch.jpg volatile/output/result_001.jpg            # Single image
./generate.sh model.jpg swatch.jpg volatile/output/result.jpg --quantity 5   # Multiple
./generate.sh fake_model.jpg swatch.jpg volatile/output/test.jpg             # Test mode (no API call)

python generate_image.py merge model.jpg swatch.jpg volatile/output/result.jpg --quantity 3
python generate_image.py list-logs --start 2025-01-01 --end 2025-01-31
python generate_image.py predict-time
```
Any model image whose filename starts with `fake_` triggers **test mode**: no provider API is called, the model image is just copied to the output path. Use this for fast disconnected development.

### Tests
```bash
pytest tests/ -v                                # All tests
pytest tests/test_web_app.py -v                 # Single file
pytest tests/test_web_app.py::test_login -v     # Single test
pytest tests/ --cov=src --cov-report=html       # With coverage
```
`pyproject.toml` sets `--cov=src` and `--cov-report=html` in `addopts` by default.

### Lint / format / type-check
```bash
black src/ tests/ *.py --line-length 88
isort src/ tests/ *.py --profile black
mypy src/
flake8 src/ tests/
```

### Developer tool (admin / diagnostics)
```bash
python developer_tool.py show-config            # Print resolved CONFIG
python developer_tool.py health-check           # System diagnostics
python developer_tool.py db-stats               # SQLite row counts
python developer_tool.py create-user EMAIL --role admin
python developer_tool.py reset-all              # Wipe SQLite DBs (dev only)
python developer_tool.py cleanup                # Clear volatile/tmp
```

### Database migrations
There is no migration framework — schema evolves via inline `ALTER TABLE` in the manager classes. Two one-shot backfill scripts exist for historical schema additions:
```bash
python migrate_add_swatch_combo_id.py
python migrate_add_timeout_column.py
```

### Deployment (git-tag-driven via Dokploy)
Push a tag matching `<branch>/<YYYY-MM-DD><letter>` and `.github/workflows/autopush-tags.yml` merges it into the target branch, which Dokploy auto-deploys:
```bash
git tag -a devshared/2025-03-15a -m "Deploy" && git push origin devshared/2025-03-15a
git tag -a prod/2025-03-15a -m "Deploy"      && git push origin prod/2025-03-15a
```

## Architecture

### Shape of the system
Single-process Flask app. Everything — HTTP, the FIFO queue worker, the monthly purging service, the APScheduler email job — runs as threads inside one Python process started by `run_web_app.py`. There is **no MCP server, no Celery, no Redis, no separate worker process**, despite what older docs may suggest.

```
HTTP request → src/web/app.py route
            → manager module (BatchManager, QueueManager, UserManager, …)
            → src/core/image_processing.py (ImageProcessor)
            → Segmind OR Gemini API (chosen by CONFIG.IMAGE_PROVIDER)
            → SQLite in volatile/db/ for state + logs
```

### Web layer (`src/web/`)
- **`app.py`** — One large Flask file (~2700 lines). All routes are defined inline; there are no blueprints. Page routes (`/dashboard`, `/new-batch`, `/review-results/<batch_id>`, `/history`, `/user-management`) and JSON routes (`/api/upload`, `/api/create-batch`, `/api/batch/<id>/status`, `/api/batch/<id>/retry`, `/api/batch/<id>/toggle-favorite`, `/api/queue/status`, `/api/users`, `/api/ngrok-status`, `/api/send-usage-stats-now`, etc.) live side by side. When adding a route, add it here and call into a manager — don't put business logic in the route handler.
- **Manager modules** instantiated once at app startup and shared by every request:
  - `batch_manager.py` — orchestrates a batch job (validation → enqueue → status tracking)
  - `queue_manager.py` — FIFO worker thread (singleton); `MAX_CONCURRENT_WORKERS = 1` by default
  - `dashboard_storage.py` — mutable per-job state in `dashboard_jobs.sqlite`, pruned to ~30 days
  - `batch_job_history_storage.py` — permanent, never-pruned history
  - `user_manager.py` — users + magic-link tokens (SQLite, see `0000-00-00_users.sql`)
  - `tags_manager.py`, `instructions_manager.py`, `models_manager.py`, `swatch_cad_manager.py` — library managers backing the UI's selectable assets
  - `cli_service.py` — thin async wrapper that spawns `generate_image.py` as a subprocess (used when web requests delegate to the CLI)

### Image processing core (`src/core/`)
- **`image_processing.py`** — `ImageProcessor` is the strategy entry point. `_setup_provider_config()` reads `CONFIG.IMAGE_PROVIDER` and dispatches to `_setup_segmind_config()` or `_setup_gemini_config()`. Provider HTTP calls live in `image_processing_helper_util.py` (`call_segmind_api`, `call_gemini_api`). To add a third provider: add a `_setup_X_config()` and a `call_X_api()`, then a branch in `merge_swatch_batch`.
- **`image_size_validator.py`** — pre-flight check against `MODEL_MAX_*`, `SWATCH_MAX_*`, `MIN_IMAGE_*` from config.
- **`image_critique_module.py`** — optional LLM-based critique pass; degrades gracefully if disabled.
- **`database.py`** — `SwatchLogger` writes to `fabric_fusion_server_logs.sqlite`. Tables are created on first connect (`_ensure_table`); there is no separate schema-apply step.
- **`purging_service.py`** — daemon thread; on day 1 of each month deletes output images + DB rows older than `PURGE_RETENTION_DAYS` (default 30).

### Background services (all started from `run_web_app.py` / `app.py`)
1. **Queue worker** — `QueueManager` daemon thread polling `dashboard_jobs.sqlite` for `queued` rows.
2. **Purging service** — `PurgingService` daemon thread, gated on day-of-month.
3. **APScheduler** — single cron job in `app.py` (~lines 192–212): 1st of month at 06:00 PT, calls `src/utils/send_monthly_usage_stats.py::send_usage_stats_email()` to email recipients in `CONFIG.USAGE_STATS_EMAIL_RECIPIENTS`. Can be triggered manually via `GET /api/send-usage-stats-now?email=…` (admin only; recipient must end in `@example.com` or `@example.org`).
4. **Email bot** — `src/email_bot/email_bot.py` handles magic-link delivery and other transactional mail. SMTP failover order is controlled by `USE_PRIMARY_SMTP` (Postfix on `host.docker.internal:25`) → backup (`SMTP_BACKUP_*`, e.g. Gmail).

### Configuration system
- `src/config.py` defines configs that inherit from `totodev.app_config_root_class.AppConfigRootClass`. The actual class names are: `PreConfigs` → `CommonAppConfig` → `DevConfig` / `TestConfig` → `AppConfigPROD`, `AppConfigDEVKAZMI`, `AppConfigDEVAJM`, `AppConfigDEVSHARED`. There is **no** `Config` / `DevelopmentConfig` / `ProductionConfig` class.
- `src/config_apply.py` builds the singleton: `CONFIG = AppConfigRootClass.dynaload(__file__)`. The active environment is chosen by a `config._THIS_IS_<LABEL>_ENV_.sh` marker file at the repo root (labels: `DEVKAZMI`, `DEVAJM`, `DEVSHARED`, `PROD`, etc.) or by `ENV_LABEL` in os.environ.
- Anywhere else in the codebase: `from src.config_apply import CONFIG` then `CONFIG["KEY"]` or `CONFIG.KEY`. Importing `config_apply` also registers LLMs (any `LLM_*_PKD` env entry) and initializes `PIPE_FACTORY` for totodev pipes.
- Key knobs: `IMAGE_PROVIDER` ("segmind" or "gemini"), `PORT` (35469), `CLI_TIMEOUT`, `ENABLE_QUEUE_MODE`, `MAX_CONCURRENT_WORKERS`, `MAX_IMAGES_PER_USER_PER_DAY`, `MAX_TOTAL_IMAGES_PER_USER`, `USAGE_STATS_EMAIL_RECIPIENTS`, `ENABLE_PURGING_SERVICE`, `PURGE_RETENTION_DAYS`.

### Persistence (`volatile/db/`)
Three SQLite files, all created lazily under `CONFIG.PROJ_DIRS['db']`:
- `fabric_fusion_server_logs.sqlite` — generation logs, error traces, timing history
- `dashboard_jobs.sqlite` — live job state (pruned ~30 days)
- A users / library DB containing tables seeded from the SQL templates in `src/image_processing/` (`0000-00-00_users.sql`, `0001-00-00_tags.sql`, `0002-00-00_instructions.sql`, `0003-00-00_models.sql`, `0004-00-00_swatch_cad.sql`)

Generated images live under `volatile/output/`, uploads under `volatile/uploads/`, magic-link emails under `src/email_bot/emails_magic_link/`.

### `totodev` submodule
`totodev/` at the repo root is a git submodule (`.gitmodules` → `git@github.com:example-org/totodev.git`) and is also listed as a packaged module in `pyproject.toml`. Initialize with `git submodule update --init`. **Never edit files under `totodev/`** — they're owned by the shared library.

### ngrok integration
On startup, `run_web_app.py` checks `http://localhost:4040/api/tunnels` for a running ngrok tunnel forwarding to `CONFIG.PORT` and exposes the public URL to the image provider so Segmind/Gemini callbacks reach localhost during dev.

## Conventions

- Use `uv` for dependency work (`uv add <pkg>`, `uv sync`), not bare `pip`.
- Python 3.11+; type hints expected on new code; `black` line length is **88** (not 100 — that's a different repo).
- New features that touch image generation should be testable via `fake_` test mode without burning API credits.
- New routes go in `src/web/app.py` inline (no blueprints) and should delegate to a manager module rather than embedding logic in the handler.
- Schema changes: add columns via inline `ALTER TABLE` in the relevant manager's init code, plus a one-shot `migrate_*.py` script at the repo root if a backfill is needed.
