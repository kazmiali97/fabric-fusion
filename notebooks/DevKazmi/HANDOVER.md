# AcmeApparel Fabric Fusion — Technical Handover Document

**Prepared for:** DevKazmi  
**Date:** 2026-09-02  
**Project:** AcmeApparel Fabric Fusion (fabric-fusion)

---

## Table of Contents

1. [Client & Problem Statement](#1-client--problem-statement)
2. [How the App Works — QA Walkthrough](#2-how-the-app-works--qa-walkthrough)
3. [Web Layer — Frontend & Backend](#3-web-layer--frontend--backend)
4. [Backend Services & Orchestrator](#4-backend-services--orchestrator)
5. [Module Breakdown](#5-module-breakdown)
6. [Business Rules & Constraints](#6-business-rules--constraints)
7. [Repo Access, Branching, & Deployments](#7-repo-access-branching--deployments)
8. [Hosting & Infrastructure](#8-hosting--infrastructure)
9. [Deployment Process & CI/CD](#9-deployment-process--cicd)
10. [Third-Party Services & Integrations](#10-third-party-services--integrations)
11. [Database Schema, Migrations & Backups](#11-database-schema-migrations--backups)
12. [Cron Jobs, Queues & Background Tasks](#12-cron-jobs-queues--background-tasks)
13. [Local Setup from Zero](#13-local-setup-from-zero)
14. [Automated Tests](#14-automated-tests)
15. [Logging & Monitoring](#15-logging--monitoring)
16. [Known Issues, Tech Debt & Workarounds](#16-known-issues-tech-debt--workarounds)
17. [Auth & Roles](#17-auth--roles)
18. [Credentials & Environment Files](#18-credentials--environment-files)

---

## 1. Client & Problem Statement

**Client:** Acme Apparel (apparel brand)  
**Internal users:** Acme Apparel staff (designers/merchandisers)

### The Problem

Acme Apparel designs apparel using fabric swatches (printed fabric patterns). Before producing physical samples, they want to visualise how a swatch will look when applied to a model wearing a garment. Traditionally this required manual Photoshop work or ordering physical strike-offs.

### The Solution

This app automates the "dress model in swatch" step using AI image generation:

1. A staff member uploads a **model photo** (fashion model wearing a garment) and a **swatch image** (fabric pattern)
2. The app calls an AI image provider (currently **Google Gemini**, previously Segmind) to generate images of the model wearing that swatch
3. Generated images are reviewed, favourited, and downloaded for internal review or client presentation
4. Batches can run multiple swatches against multiple models in a matrix ("batch mode"), generating combinations automatically

The app is **internal-only** — access is gated by email allowlist + magic link authentication.

---

## 2. How the App Works — QA Walkthrough

### Happy Path — Single Batch

| Step | What the user does | What happens under the hood |
|------|-------------------|-----------------------------|
| 1 | Navigate to `/login`, enter email | Flask checks user exists in `users` table and is active |
| 2 | Receive magic-link email, click it | `verify_magic_link()` validates token + expiry; sets `session['user_email']` |
| 3 | Redirected to `/dashboard` | `DashboardJobStorage.get_all_jobs()` renders recent batches |
| 4 | Click "New Batch" → `/new-batch` | Page loads model library, swatch-CAD library, instructions library |
| 5 | Upload model image via `/api/upload` | File validated (type, size ≤8MB, dims ≤3000×3000px); saved to `volatile/uploads/` |
| 6 | Upload swatch image via `/api/upload` | Same validation |
| 7 | Fill in batch name, quantity, instructions; click Submit → `/api/create-batch` | `BatchManager.create_batch()` creates a DB record; `QueueManager.add_to_queue()` enqueues it |
| 8 | Dashboard shows job as "queued" → "processing" | Queue worker picks it up; calls `ImageProcessor.merge_swatch_batch()` → Gemini API |
| 9 | Navigate to `/review-results/<batch_id>` | Generated image thumbnails are shown; user clicks heart icon to favourite |
| 10 | Download button | `GET /api/batch/<batch_id>/download-favorites` or download-all |

### Matrix Batch Mode

The user selects **multiple models** and **multiple swatch-CAD combos** from the library. The app generates a Cartesian product of combinations. Each combination is its own generation call. Images are tagged with `swatch_combo_id` so the review UI can filter by swatch.

### QA Test Cases to Verify

| Scenario | Expected Outcome |
|----------|-----------------|
| Login with unregistered email | Flash message: "Email not registered"; no magic link sent |
| Login with inactive user email | Flash message: user not found; no magic link sent |
| Upload file > 8MB | HTTP 413 / error flash "File too large" |
| Upload image > 3000×3000px | Error: "Model image dimensions exceed maximum" |
| Upload unsupported file type (e.g. `.docx`) | Error: "File type not allowed" |
| Submit batch without uploading files | Validation error from `/api/create-batch` |
| Submit batch with `fake_model.jpg` (starts with `fake_`) | Test mode: no API call, model image copied to output |
| Batch succeeds | Status transitions: `queued` → `processing` → `completed`; images appear in review |
| Batch fails (provider error) | Status → `failed`; retry button visible; error message shown |
| User hits daily limit (default 50 images) | Error from `/api/user/image-usage`; UI shows red warning badge |
| Admin-only route accessed by non-admin | 403 response |
| Magic link used twice | Second use: token already cleared → login fails, redirect to `/login` |
| Magic link used after 30 min | Token expired in DB → login fails |
| `/bypass-wp` route with correct code | Auto-logs in as admin (dev-only shortcut; disabled in prod by empty `BYPASS_WP_CODE`) |

### Test Mode (Offline Dev)

Name a model image starting with `fake_` (e.g. `fake_model.jpg`). The app detects this and copies the model image to the output path without calling any AI provider. Use this to test the full batch/queue/review flow without burning API credits.

---

## 3. Web Layer — Frontend & Backend

### Flask Application (`src/web/app.py`)

One large file (~2700+ lines). No blueprints — all routes are inline. Managers are instantiated once at module load time and shared across all requests.

#### Page Routes

| Route | Auth | Purpose |
|-------|------|---------|
| `GET /` | Public | Redirect: logged in → `/dashboard`, else → `/login` |
| `GET/POST /login` | Public | Email input → trigger magic link email |
| `GET /login/verify` | Public | Consume magic link token; set session |
| `GET /logout` | Public | Clear session |
| `GET/POST /bypass-wp` | Public (dev) | Dev shortcut login with `BYPASS_WP_CODE`; disabled in prod |
| `GET /dashboard` | Login | Main dashboard; lists recent batches |
| `GET /new-batch` | Login | New batch creation form |
| `GET /history` | Login | Permanent batch history (never pruned) |
| `GET /export-history` | Login | Download history as CSV |
| `GET /review-results/<batch_id>` | Login | Review generated images for a batch |
| `GET /user-management` | Login (admin check in template) | User list and management UI |
| `GET /models` | Login | Model image library |
| `GET /swatch-cad` | Login | Swatch + CAD combo library |
| `GET /custom-instructions` | Login | Instructions library |
| `GET /tags` | Login | Tag management |
| `GET /purge` | Login | Manual purge trigger UI |

#### API Routes

| Route | Method | Auth | Purpose |
|-------|--------|------|---------|
| `/api/upload` | POST | Login | Upload model or swatch image; returns filename |
| `/api/create-batch` | POST | Login | Create batch job and enqueue it |
| `/api/batch/<id>/status` | GET | Login | Poll batch processing status |
| `/api/batch/<id>/toggle-favorite` | POST | Login | Mark/unmark batch as favourite |
| `/api/batch/<id>/retry` | POST | Login | Re-queue a failed batch |
| `/api/batch/<id>/generate-more` | POST | Login | Generate additional images for a batch |
| `/api/batch/<id>/queue-position` | GET | Login | Get current queue position |
| `/api/batch/<id>/remove-from-queue` | POST | Login | Cancel a queued batch |
| `/api/batch/<id>/download-favorites` | GET | Login | ZIP download of favourited images |
| `/api/batch/<id>/download-image/<image_id>` | GET | Login | Download a single image |
| `/api/batch/<id>/download-all` | GET | Login | ZIP download of all batch images |
| `/api/batch/<id>/toggle-favorite-image/<image_id>` | POST | Login | Favourite a specific image |
| `/api/user/image-usage` | GET | Login | Get image quota usage for current user |
| `/api/queue/status` | GET | Login | Queue depth and current job |
| `/api/queue/stats` | GET | Login | Queue statistics |
| `/api/users` | GET | Login | List all users (admin-only logic in handler) |
| `/api/users` | POST | Login | Create new user |
| `/api/users/<email>` | GET | Login | Get user by email |
| `/api/users/<email>` | PUT | Login | Update user (role, active status) |
| `/api/ngrok-status` | GET | Public | Detect ngrok tunnel (dev tool) |
| `/api/purge-status` | GET | Login | Purging service state |
| `/api/purge-now` | POST | Login | Manual purge trigger |
| `/api/send-usage-stats-now` | GET | Login (admin-only) | Trigger usage stats email |
| `/api/tags`, `/api/tags/<id>` | GET/POST/PUT/DELETE | Login | Tag CRUD |
| `/api/tags/entity/<type>/<id>` | GET/PUT | Login | Tag associations |
| `/api/instructions`, `/api/instructions/<id>` | GET/POST/PUT/DELETE | Login | Instructions CRUD |
| `/api/models`, `/api/models/<id>` | GET/POST/PUT/DELETE | Login | Model library CRUD |
| `/api/swatch-cad`, `/api/swatch-cad/<id>` | GET/POST/PUT/DELETE | Login | Swatch-CAD combo CRUD |
| `/api/migrate/swatch-combo-ids` | POST | Login | One-off data migration |
| `/static/<filename>` | GET | Public | Versioned static assets |
| `/uploads/<filename>` | GET | Login | Serve uploaded images |
| `/output/<filename>` | GET | Login | Serve generated images |

### Frontend (Jinja2 + vanilla JS)

Templates live in `src/web/templates/`. There is no separate JS framework — all interactivity is vanilla JS fetching JSON from the API routes above.

Key templates:

| Template | Purpose |
|----------|---------|
| `base.html` | Layout, nav bar, session user injection |
| `login.html` | Magic link request form |
| `dashboard.html` | Job list with status badges, polling via `setInterval` |
| `new_batch.html` | Upload + library selectors; batch creation form |
| `review_results.html` | Image grid with favourite/download controls |
| `history.html` | Permanent job history table with CSV export |
| `user_management.html` | User table with role toggle and create form |
| `models.html` / `swatch_cad.html` / `custom_instructions.html` / `tags.html` | Library management pages |
| `purge.html` | Manual purge controls + last-run info |

Static assets (CSS, JS) are in `src/web/static/`. They are served with a cache-busting version query string via `get_static_version()`.

---

## 4. Backend Services & Orchestrator

All services run as **daemon threads** inside the single Flask process. There is no Celery, Redis, or separate worker process.

### Startup Sequence (`src/web/app.py` module load)

1. `setup_logging()` — configures file + console handlers; log file at `volatile/logs/web_app.log`
2. `SwatchLogger` — opens/creates `volatile/logs/fabric_fusion_server_logs.sqlite`
3. `CLIService` — thin wrapper (no threads yet)
4. `DashboardJobStorage` — opens/creates `volatile/logs/dashboard_jobs.sqlite`
5. `BatchJobHistoryStorage` — permanent history storage
6. `PurgingService()` — instantiated (not yet started)
7. `QueueManager()` — singleton instantiated (not yet started)
8. `BatchManager` — wired together with logger, cli_service, dashboard_storage, queue_manager
9. `UserManager` — opens/creates `volatile/db/image_processing.sqlite3`; runs DB migrations; creates default admin if missing
10. `TagsManager`, `InstructionsManager`, `ModelsManager`, `SwatchCADManager` — all open `image_processing.sqlite3`
11. `queue_manager.start()` — starts the FIFO worker thread
12. `purging_service.start()` — starts the monthly purge thread
13. APScheduler starts — registers monthly usage stats cron job
14. First-run email check — fires initial stats email in background if table is new
15. Background swatch_combo_id migration — checks and repairs any legacy data

---

## 5. Module Breakdown

### `src/web/app.py`
The entire web application in one file. All routes, auth decorators, startup wiring, signal handlers. When adding routes: add inline here, delegate business logic to a manager.

### `src/web/batch_manager.py` — `BatchManager`
Orchestrates a batch lifecycle: create → validate images → write to dashboard_storage → enqueue. Key methods:
- `create_batch()` — validates image dimensions, writes to SQLite, returns batch_id
- `queue_for_processing()` — delegates to QueueManager or falls back to immediate processing
- `start_processing_immediate()` — kicks off CLI service in a thread (non-queue mode)

### `src/web/queue_manager.py` — `QueueManager` (singleton)
FIFO worker thread. Polls `dashboard_jobs.sqlite` for `status='queued'` rows.  
`MAX_CONCURRENT_WORKERS = 1` by default — strict FIFO, one job at a time.  
Uses `_wake_event` (threading.Event) so new jobs are picked up immediately without waiting for poll interval.

### `src/web/dashboard_storage.py` — `DashboardJobStorage`
Mutable live job state in `dashboard_jobs.sqlite`. Rows are pruned after ~30 days. Syncs to `BatchJobHistoryStorage` on every write for permanent record.

Schema (inline `CREATE TABLE`):
```sql
dashboard_jobs (
    batch_id TEXT PRIMARY KEY,
    name, status, created_at, updated_at, progress,
    user_email, model_image_name/path/url,
    swatch_image_name/path/url, cad_design_name/path/url,
    instructions, instruction_id, quantity, timeout_minutes,
    generated_images TEXT,   -- JSON array
    error_message,
    matrix_combinations TEXT, -- JSON array
    queue_position, queued_at
)
```

### `src/web/batch_job_history_storage.py` — `BatchJobHistoryStorage`
Permanent history, never pruned. Written in parallel with every `DashboardJobStorage` update. Powers the `/history` page.

### `src/web/user_manager.py` — `UserManager`
SQLite-backed user management. Schema in `src/image_processing/0000-00-00_users.sql`.  
Magic link flow: generate `secrets.token_urlsafe(32)` → store in DB with 30-min expiry → email user → on click, verify token + expiry → clear token → set session.  
SMTP failover: primary (Postfix on `host.docker.internal:25`) → backup (from `SMTP_CONFIG_PKD` env var, typically Mailgun).

### `src/web/tags_manager.py` — `TagsManager`
Many-to-many tag system. Tags can be applied to models, swatch-CAD combos, instructions. Stores in `tags` and `tag_associations` tables.

### `src/web/instructions_manager.py` — `InstructionsManager`
Library of reusable prompt instructions. Staff select one when creating a batch. Stored in `base_instructions` table.

### `src/web/models_manager.py` — `ModelsManager`
Library of model images. Staff upload once, reuse across batches. Stored in `models` table; files in `volatile/uploads/`.

### `src/web/swatch_cad_manager.py` — `SwatchCADManager`
Library of swatch + optional CAD design pairs. One upload creates one "combo" used in matrix batches. Stored in `swatch_cad_combos` table.

### `src/web/cli_service.py` — `CLIService`
Async wrapper that shells out to `generate_image.py` as a subprocess. Used when the web app delegates generation to the CLI path.

### `src/core/image_processing.py` — `ImageProcessor`
Strategy entry point for image generation.  
- `_setup_provider_config()` reads `CONFIG.IMAGE_PROVIDER` ("gemini" or "segmind")
- `_setup_gemini_config()` / `_setup_segmind_config()` load API keys from CONFIG/env
- `merge_swatch_batch()` is the main generation method; dispatches to `call_gemini_api` or `call_segmind_api`
- Optional `ImageCritique` pass (disabled by default; requires `ENABLE_IMAGE_CRITIQUE=True` and an LLM key)

### `src/core/image_processing_helper_util.py`
Raw API call functions:
- `call_gemini_api()` — sends model + swatch images to Gemini; parses returned image bytes
- `call_segmind_api()` — sends to Segmind workflow endpoint; polls for result URL
- `validate_image_dimensions()`, `validate_image_for_api()` — pre-flight checks

### `src/core/image_size_validator.py` — `ImageSizeValidator`
Pre-flight checks: file size, pixel dimensions, format. Uses Pillow.

### `src/core/database.py` — `SwatchLogger`
Append-only generation log in `fabric_fusion_server_logs.sqlite`. WAL mode, connection pool (size 1), exponential backoff on lock. Table: `image_logs` (batch_id, model_image, swatch_image, output_file, succeeded, error_message, duration_seconds, etc.).

### `src/core/purging_service.py` — `PurgingService`
Daemon thread. Wakes every hour, checks if it's day 1 of the month and hasn't run yet this month. On trigger:
1. Deletes files from `volatile/output/` older than `PURGE_RETENTION_DAYS` (30)
2. Deletes `image_logs` rows older than cutoff
3. Deletes `dashboard_jobs` rows older than cutoff
4. Cleans DB entries referencing deleted files
Does **not** touch `volatile/uploads/`, model library, or swatch-CAD files.

### `src/core/image_critique_module.py` — `ImageCritique`
Optional LLM-based quality scorer for generated images. Currently disabled (`ENABLE_IMAGE_CRITIQUE=False`). Would require `LLM_O4_AZURE_PKD` config key.

### `src/utils/send_monthly_usage_stats.py`
Generates per-user image generation stats for the past month and emails them to `USAGE_STATS_EMAIL_RECIPIENTS`. Called by APScheduler on the 1st of each month at 06:00 PT. Also callable via `GET /api/send-usage-stats-now` (admin only, recipient must be `@example.com` or `@example.org`).

### `src/email_bot/email_bot.py`
Runs as a **separate process** (`& python3 src/email_bot/email_bot.py` in CMD). Handles transactional email (magic links). Has its own SMTP failover logic matching `UserManager._send_magic_link_email`.

### `generate_image.py` (CLI)
Fire-based CLI entry point. Subcommands:
- `merge <model> <swatch> <output> [--quantity N]` — generate images
- `list-logs --start YYYY-MM-DD --end YYYY-MM-DD` — query the log DB
- `predict-time` — estimate generation time based on history  
Test mode: if model filename starts with `fake_`, no API call is made.

---

## 6. Business Rules & Constraints

| Rule | Config Key | Default | Where Enforced |
|------|-----------|---------|---------------|
| Max images per user per day | `MAX_IMAGES_PER_USER_PER_DAY` | 50 | `/api/user/image-usage` + `create_batch` |
| Max total images per user (lifetime) | `MAX_TOTAL_IMAGES_PER_USER` | 500 | Same |
| Max file upload size | `MAX_FILE_SIZE_BYTES` | 16MB | Flask `MAX_CONTENT_LENGTH` + route handler |
| Max image file size | `MAX_IMAGE_FILE_SIZE_BYTES` | 8MB | `validate_image_file()` |
| Max model image resolution | `MODEL_MAX_WIDTH/HEIGHT_PIXELS` | 3000×3000 | `BatchManager._validate_image_dimensions()` |
| Max swatch image resolution | `SWATCH_MAX_WIDTH/HEIGHT_PIXELS` | 3000×3000 | Same |
| Min image resolution | `MIN_IMAGE_WIDTH/HEIGHT_PIXELS` | 500×500 | `validate_image_file()` |
| Allowed file extensions | `ALLOWED_EXTENSIONS` | png, jpg, jpeg, webp, ai, eps, svg, pdf | `allowed_file()` |
| Queue concurrency | `MAX_CONCURRENT_WORKERS` | 1 | `QueueManager` |
| Queue poll interval | `QUEUE_POLL_INTERVAL` | 0.5s | `QueueManager._worker_loop()` |
| CLI generation timeout | `CLI_TIMEOUT` | 600s | `CLIService` |
| Magic link expiry | hardcoded | 30 minutes | `UserManager.magic_link_expiry_minutes` |
| Output image retention | `PURGE_RETENTION_DAYS` | 30 days | `PurgingService` |
| Purge runs on | `PURGE_RUN_DAY_OF_MONTH` | 1st of month | `PurgingService._purge_loop()` |
| Usage warning threshold (daily) | `USAGE_WARNING_THRESHOLD` | ≤10 remaining → yellow | Frontend badge |
| Usage critical threshold (daily) | `USAGE_CRITICAL_THRESHOLD` | ≤5 remaining → red | Frontend badge |
| Send-usage-stats-now recipient whitelist | hardcoded | `@example.com` or `@example.org` | Route handler |

### Upload Library vs Ad-hoc Upload

Users can either:
- **Upload ad-hoc**: upload model/swatch directly in the "New Batch" form (one-time use)
- **Use from library**: select a pre-uploaded model from the models library or a swatch-CAD combo from the swatch-CAD library (reusable)

Matrix batches **require** the library approach (library combos are what gets cross-producted).

---

## 7. Repo Access, Branching & Deployments

### Branches

| Branch | Deploys To | Notes |
|--------|-----------|-------|
| `develop` | Dev server (`dev.fabricfusion.example.com`) | Auto-deploys on every push via GitHub Actions |
| `scoping` | (default/main branch) | Planning docs, not deployed |
| `prod` | Production (`fabricfusion.example.com`) | Deployed by pushing a tag matching `v*.*.*` |

### How Branches Map to Config Classes

| Branch / ENV_LABEL | Config Class |
|-------------------|-------------|
| `DEVKAZMI` | `AppConfigDEVKAZMI` |
| `DEVAJM` | `AppConfigDEVAJM` |
| `DEVSHARED` | `AppConfigDEVSHARED` |
| `PROD` | `AppConfigPROD` |

The active config is chosen by:
1. A marker file at repo root: `config._THIS_IS_<LABEL>_ENV_.sh` (local dev), OR
2. The `ENV_LABEL` environment variable (Dokploy/Docker)

### Git Submodule

`totodev/` is a git submodule pointing to `git@github.com:example-org/totodev.git`.  
After cloning: `git submodule update --init`  
**Never edit files under `totodev/`** — they're owned by the shared library repo.

---

## 8. Hosting & Infrastructure

### Environments

| Environment | URL | Server | Config |
|-------------|-----|--------|--------|
| Dev/Shared | `https://dev.fabricfusion.example.com` | Azure VM (`/opt/fabric-fusion/`) | `AppConfigDEVSHARED` |
| Production | `https://fabricfusion.example.com` | Azure VM (`/opt/fabricfusion.example.com/`) | `AppConfigPROD` |

### Infrastructure Stack

- **Server**: Azure VM running Ubuntu (user `azureuser`)
- **Container runtime**: Docker + Docker Compose
- **Reverse proxy**: Traefik (part of Dokploy infrastructure) — handles HTTPS termination and routing via `Host()` rules
- **SSL**: Let's Encrypt via Traefik's `certResolver=letsencrypt`
- **DNS**: Domain `fabricfusion.example.com` — DNS ownership is with Acme Apparel / Northwind Studio; SSL managed automatically by Traefik
- **Dokploy**: Deployment management platform running on the same Azure VM; manages environment variables, container lifecycle, and named volumes

### Port

App runs on port **35469** (inside container). Traefik routes `websecure` (443) traffic to this port.

### Named Volumes (Production)

`fabric-fusion-volatile` — Docker named volume mounted at `/app/volatile`. Contains all runtime data: uploads, generated images, SQLite databases, logs. **This volume must be backed up** (see §13).

### Accounts that Need Transferring

- Azure VM access (SSH key via `secrets.SSH_PRIVATE_KEY` in GitHub)
- Dokploy access
- Domain DNS access
- Gemini API key (currently in `GEMINI_API_KEY` env var in Dokploy)
- Segmind API key (in `SEGMIND_API_KEY` env var — currently inactive)
- SMTP credentials (in `SMTP_CONFIG_PKD` env var in Dokploy)

---

## 9. Deployment Process & CI/CD

### CI/CD Pipeline (`.github/workflows/deploy.yml`)

**Push to `develop`** → auto deploys to dev server:
1. rsync repo files to `/opt/fabric-fusion/` (excludes `.git`, `totodev`, `volatile`, `config._THIS_IS_*`)
2. SSH: `docker compose up -d --build`

**Push a tag matching `v*.*.*`** → deploys to production:
1. rsync repo files to `/opt/fabricfusion.example.com/`
2. SSH: `docker compose down && docker compose up -d --build`

GitHub Secrets required:
- `SSH_HOST` — server IP/hostname
- `SSH_USER` — `azureuser`
- `SSH_PRIVATE_KEY` — SSH private key for the Azure VM

### How to Ship (Manual)

```bash
# Deploy to dev
git push origin develop

# Deploy to production
git tag v1.2.3 -m "Release notes"
git push origin v1.2.3
```

### How to Roll Back

SSH to the server and deploy the previous image tag:

```bash
ssh azureuser@<SERVER_IP>
cd /opt/fabricfusion.example.com
sudo docker compose down
git checkout <previous-tag>
sudo docker compose up -d --build
```

Or re-push the previous git tag to re-trigger the pipeline.

### Dockerfile (Multi-Stage)

```
Stage 1 (builder): python:3.11-slim
  - Install uv
  - Install all deps via uv into system Python
  - Copy source + install project editable

Stage 2 (runtime-slim): python:3.11-slim
  - Copy site-packages from builder (not affected by volume mounts)
  - Copy source files
  - EXPOSE 35469
  - CMD: python3 src/email_bot/email_bot.py & python3 run_web_app.py
```

The two-stage build means the volume mount at `/app/volatile` cannot shadow installed packages.

---

## 10. Third-Party Services & Integrations

| Service | Purpose | Key / Credential | Where Configured | Who Owns It |
|---------|---------|-----------------|-----------------|-------------|
| **Google Gemini** | Primary AI image generation | `GEMINI_API_KEY` | Dokploy env var | Northwind Studio / Acme Apparel |
| **Segmind** | Legacy/fallback AI provider | `SEGMIND_API_KEY` | Dokploy env var | Northwind Studio |
| **Mailgun** (or similar SMTP) | Transactional email (magic links, usage stats) | `SMTP_CONFIG_PKD` (packed format: `smtp_server=...\|smtp_port=...\|email_address=...\|password=...`) | Dokploy env var | Northwind Studio |
| **Postfix** (local) | Primary SMTP in production (`host.docker.internal:25`) | No credentials; relies on server's Postfix install | `USE_PRIMARY_SMTP=True` in prod config | Server admin |
| **ngrok** | Dev tunnel for localhost (optional) | ngrok account | Local dev only | Developer |
| **GitHub Actions** | CI/CD | `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY` secrets | GitHub repo Settings → Environments | Northwind Studio |
| **Azure** | Hosting VM | SSH key | GitHub secret | Northwind Studio |

### Switching AI Provider

Change `IMAGE_PROVIDER` in config (or env var) from `"gemini"` to `"segmind"`. Both providers are wired up; only the active one is called. Provider selection is in `ImageProcessor._setup_provider_config()`.

### Gemini Model

Currently: `gemini-3.1-flash-image-preview` for image generation.  
`GEMINI_IMAGE_MODEL` config key controls this.  
Available models can be listed with `python list_gemini_models.py` (if present).

---

## 11. Database Schema, Migrations & Backups

### Databases

All SQLite files live under `volatile/db/` (path from `CONFIG["DB_DIR"]`). In production, this is inside the `fabric-fusion-volatile` Docker named volume.

| File | Manager | Purpose |
|------|---------|---------|
| `volatile/logs/fabric_fusion_server_logs.sqlite` | `SwatchLogger` | Append-only generation audit log |
| `volatile/logs/dashboard_jobs.sqlite` | `DashboardJobStorage` | Live job state; pruned after 30 days |
| `volatile/db/image_processing.sqlite3` | `UserManager`, `TagsManager`, etc. | Users, tags, instructions, models, swatch-CAD combos |
| `volatile/db/purging_service_last_run.json` | `PurgingService` | Last purge timestamp (not a DB) |

### Schema Summary

**`image_logs`** (`fabric_fusion_server_logs.sqlite`):
```sql
id, batch_id, model_image, swatch_image, cad_design, output_file,
exec_datetime, succeeded, error_message, log_message,
batch_start_time, duration_seconds, critique_score
```

**`dashboard_jobs`** (`dashboard_jobs.sqlite`):
```sql
batch_id (PK), name, status, created_at, updated_at, progress,
user_email, model_image_name/path/url, swatch_image_name/path/url,
cad_design_name/path/url, instructions, instruction_id, quantity,
timeout_minutes, generated_images (JSON), error_message,
matrix_combinations (JSON), queue_position, queued_at
```

**`users`** (`image_processing.sqlite3`, seeded from `0000-00-00_users.sql`):
```sql
id, email (UNIQUE), is_admin, is_active, created_at, last_login,
magic_link_token, magic_link_expiry
```

**`tags`** + **`tag_associations`** (`0001-00-00_tags.sql`):
```sql
tags: id, name (UNIQUE), count, created_at, updated_at
tag_associations: id, tag_id (FK), entity_type, entity_id, created_at
```

**`base_instructions`** (`0002-00-00_instructions.sql`):
```sql
id, title, text, created_at, updated_at, is_active
```

**`models`** (`0003-00-00_models.sql`):
```sql
id, name, file_path, file_url, file_size, mime_type, created_at, updated_at, is_active
```

**`swatch_cad_combos`** (`0004-00-00_swatch_cad.sql`):
```sql
id, name, swatch_image_path/url, cad_image_path/url,
swatch_file_size, cad_file_size, swatch_mime_type, cad_mime_type,
created_at, updated_at, is_active
```

### Migrations

There is **no migration framework**. Schema evolution happens two ways:

1. **`ALTER TABLE` in manager `__init__`**: On every startup, each manager checks for missing columns and adds them. Example in `DashboardJobStorage._init_database()`:
   ```python
   if 'timeout_minutes' not in columns:
       conn.execute("ALTER TABLE dashboard_jobs ADD COLUMN timeout_minutes INTEGER DEFAULT 4")
   ```

2. **One-shot scripts at repo root** for backfill migrations:
   - `migrate_add_swatch_combo_id.py`
   - `migrate_add_timeout_column.py`

Run these manually after deploying a schema change that requires data backfill.

### Seed Data

SQL files in `src/image_processing/` are applied via `DbJig.upgrade()` on first startup. They create tables (idempotent `CREATE TABLE IF NOT EXISTS`) — they don't insert rows.

### Backup / Restore

**There is no automated backup configured.** Manual procedure:

```bash
# SSH to server
ssh azureuser@<SERVER_IP>

# Backup the named volume contents
docker run --rm \
  -v fabric-fusion-volatile:/data \
  -v /tmp:/backup \
  alpine tar czf /backup/volatile-backup-$(date +%Y%m%d).tar.gz /data

# Copy backup off-server
scp azureuser@<SERVER_IP>:/tmp/volatile-backup-*.tar.gz ./

# Restore
docker run --rm \
  -v fabric-fusion-volatile:/data \
  -v /tmp:/backup \
  alpine sh -c "cd /data && tar xzf /backup/volatile-backup-<DATE>.tar.gz --strip 1"
```

**Recommendation**: Set up a cron job on the Azure VM to snapshot the volume weekly and upload to Azure Blob Storage.

---

## 12. Cron Jobs, Queues & Background Tasks

| Task | When | What it does | What breaks if it doesn't run |
|------|------|-------------|-------------------------------|
| **Queue worker** (`QueueManager`) | Continuously (poll every 0.5s) | Picks up `queued` jobs, runs image generation, updates status | Jobs stay `queued` forever; no images are generated |
| **Purging service** (`PurgingService`) | 1st of each month | Deletes output images + DB rows older than 30 days | `volatile/output/` and `dashboard_jobs.sqlite` grow unbounded; disk fills |
| **APScheduler** (usage stats email) | 1st of month at 06:00 PT | Emails per-user generation stats to `USAGE_STATS_EMAIL_RECIPIENTS` | Stakeholders don't get monthly report; not critical to operation |
| **Email bot** (`email_bot.py`) | Continuous (separate process) | Delivers transactional email | Magic link emails not sent; login broken |

### Queue Worker Detail

`QueueManager` is a singleton running one daemon thread. It queries `dashboard_jobs` for rows with `status='queued'`, ordered by `queue_position`. It processes one job at a time (`MAX_CONCURRENT_WORKERS=1`). After a job completes (success or failure), it immediately checks for the next job. Uses `_wake_event` to avoid sleeping when a new job arrives.

### Checking Health

```bash
# Are all containers running?
docker ps

# Is the queue worker alive? (check logs)
docker logs fabric-fusion-web --tail 50

# Is the email bot running?
docker exec fabric-fusion-web pgrep -f email_bot.py

# Trigger usage stats email manually (must be admin)
curl -b cookies.txt "https://fabricfusion.example.com/api/send-usage-stats-now?email=you@example.com"
```

---

## 13. Local Setup from Zero

### Prerequisites

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) — `pip install uv` or `brew install uv`
- Git
- (Optional) ngrok for tunnel testing

### Steps

```bash
# 1. Clone repo
git clone <repo-url> fabric-fusion
cd fabric-fusion

# 2. Init git submodule
git submodule update --init

# 3. Install dependencies
uv sync

# 4. Set up env config
cp .env.example .env
# Edit .env — set GEMINI_API_KEY (or SEGMIND_API_KEY), FLASK_SECRET_KEY, etc.

# 5. Set the env marker file (choose one)
touch config._THIS_IS_DEVKAZMI_ENV_.sh   # Uses AppConfigDEVKAZMI

# 6. Run the app
python run_web_app.py
# → http://localhost:35469
```

### Gotchas

- **`volatile/` directory**: Created automatically on first run. Never commit it — it's gitignored.
- **totodev submodule**: Must run `git submodule update --init`. If missing, imports will fail with `ModuleNotFoundError: No module named 'totodev'`.
- **Email in dev**: Set `UNSECURED_LOGIN_EMAIL=test@fakemail.com` (already set by `run_web_app.py`). This bypasses magic link auth and auto-logs in as that user. Don't use in production.
- **Magic link SMTP in dev**: If you need to test real emails, configure `SMTP_BACKUP_*` env vars or set `SMTP_CONFIG_PKD`.
- **Port conflict**: If port 35469 is in use: `python kill_port.py 35469`
- **Test mode**: Use a model image named `fake_*.jpg` to skip API calls.
- **Config class selection**: Must have either a `config._THIS_IS_<LABEL>_ENV_.sh` file or `ENV_LABEL` in env. Without either, `dynaload` will raise.
- **`uv` only**: Do not use `pip install`. Always `uv add <pkg>` for new deps.

### Docker Dev

```bash
docker compose up --build
# → http://localhost:35469
# Auto-login with UNSECURED_LOGIN_EMAIL=test@example.com
```

---

## 14. Automated Tests

### Test Suite Location

`tests/` directory. Run with:

```bash
uv run pytest tests/ -v                     # All tests
uv run pytest tests/test_web_app.py -v      # Single file
uv run pytest tests/ --cov=src --cov-report=html   # With coverage
```

### Test Files

| File | What it covers |
|------|---------------|
| `test_web_app.py` | Web routes, auth, file uploads, batch creation |
| `test_batch_validation.py` | Batch input validation |
| `test_cli_merge.py` | CLI merge command integration |
| `test_cli_service_mock.py` | CLIService with mocked subprocess |
| `test_config.py` | Config class loading and key access |
| `test_config_template.py` | Config template validation |
| `test_direct_cli.py` | Direct CLI invocation |
| `test_download_naming.py` | Download ZIP file naming logic |
| `test_env_override.py` | Environment variable overrides |
| `test_final_integration.py` | End-to-end integration |
| `test_image_cleaning.py` | Image file cleanup |
| `test_image_critique.py` | Image critique module |
| `test_image_dimensions.py` | Image dimension validation |
| `test_image_upload.py` | File upload validation |
| `test_longer_timeout.py` | Batch timeout handling |
| `test_ngrok_detection.py` | ngrok tunnel detection |
| `test_purging_monthly.py` | Purging service logic |
| `test_segmind_api.py` / `test_segmind_api_update.py` | Segmind API calls |
| `test_timeout_parameter.py` | Timeout parameter passing |

### Coverage

Coverage is generated in `htmlcov/` after `pytest --cov`. Coverage includes `src/` only.

### What's Not Covered

- Live AI provider calls (Gemini/Segmind) — tests mock or use fake mode
- Email delivery — SMTP is typically mocked
- Production environment validation
- The full Docker build and Traefik routing

---

## 15. Logging & Monitoring

### Log Files

| Log | Location | What's in it |
|-----|---------|-------------|
| Web app | `volatile/logs/web_app.log` | All Flask + manager + service logs |
| Console | stdout (docker logs) | Same as web_app.log |
| Generation audit | `volatile/logs/fabric_fusion_server_logs.sqlite` → `image_logs` table | Per-image: success/fail, timing, error messages |

### Viewing Logs

```bash
# Docker production
docker logs fabric-fusion-web --tail 100 -f

# Direct file (on server)
tail -f /app/volatile/logs/web_app.log

# Query generation history via CLI
python generate_image.py list-logs --start 2026-08-01 --end 2026-08-31
```

### Monitoring

There is **no external monitoring service** (no Sentry, no Datadog, no UptimeRobot). The only alerting is:
- Docker healthcheck (pings `http://localhost:35469/` every 30s; 3 failures = unhealthy)
- Monthly usage stats email to `lead@example.com` and `dev1@example.org`

**Recommendation**: Add UptimeRobot or a similar free uptime monitor against the production URL.

### When Something Breaks

1. `docker logs fabric-fusion-web --tail 200` — look for ERROR/CRITICAL lines
2. Check `volatile/logs/web_app.log` on the server volume
3. Query `image_logs` to see which batches failed and why
4. Check `dashboard_jobs` for stuck `processing` jobs
5. Check email bot: `docker exec fabric-fusion-web pgrep -f email_bot.py`

---

## 16. Known Issues, Tech Debt & Workarounds

| Issue | Impact | Workaround / Status |
|-------|--------|-------------------|
| **`app.py` is a 2700-line monolith** | Hard to navigate; all routes inline, no blueprints | Deliberate — kept simple for the project scale. If routes grow significantly, split into blueprints. |
| **No automated DB backup** | Data loss risk if the Docker volume is lost | Manual backups only (see §11). Needs automation. |
| **No external monitoring** | Silent failures possible | Add UptimeRobot or equivalent. |
| **Inline ALTER TABLE migrations** | Column additions happen on every startup (no-op if column exists, but adds startup cost) | Low risk for current scale. A proper Alembic setup would be cleaner. |
| **One-shot migration scripts** | `migrate_add_swatch_combo_id.py` etc. must be run manually; easy to forget | Documented; low risk now that they've been applied. |
| **Magic link email delivery** | In dev, magic links are logged to stdout but not always sent | Set `UNSECURED_LOGIN_EMAIL` in dev or configure SMTP. |
| **`docker-compose.yml` healthcheck uses `pgrep -f email_bot.py`** | Email bot crashing doesn't restart the container — only the web process restarts | Replaced in `docker-compose.dokploy.yml` with a simpler urllib check. The dev compose still has the old check. |
| **Image critique disabled** | `ENABLE_IMAGE_CRITIQUE=False`; infrastructure is there but requires Azure LLM key | Intentional — not needed for current usage. |
| **`swatch_combo_id` auto-migration on startup** | Background migration runs if legacy batch data is found | This is a one-time fix that was added inline. Can be removed once all servers have migrated. |
| **`AUTO_RESIZE_GENERATED_IMAGES` config exists but is force-disabled in code** | Config key is misleading; resize is hardcoded off | See `image_processing.py:99` — `auto_resize = False` overrides the config. |
| **Segmind still wired** | Dead code path unless `IMAGE_PROVIDER=segmind` | Kept in case Gemini has outages. Low maintenance burden. |
| **`requests` used for ngrok check and Segmind calls** | Synchronous `requests` inside async context | Not on the hot path; acceptable for now. |

---

## 17. Auth & Roles

### Auth Model

**Magic link only** — no passwords. Flow:

1. User enters email at `/login`
2. If email exists in `users` table and `is_active=True`: a 32-byte URL-safe token is generated, stored in DB with 30-min expiry, and emailed
3. User clicks link → `/login/verify?token=<token>&email=<email>`
4. Token validated against DB (email + token + expiry + is_active). If valid: token cleared, `last_login` updated, session set
5. Subsequent requests: `@login_required` decorator checks `session['user_email']`

### Roles

Two roles only:

| Role | `is_admin` | Capabilities |
|------|-----------|-------------|
| `user` | `False` | Create batches, view own history, manage library, download images |
| `admin` | `True` | Everything above + user management, send usage stats email, access admin-only API routes |

Admin checks are enforced in individual route handlers (not a decorator), so check the handler when in doubt.

### Dev Bypass

In development, `UNSECURED_LOGIN_EMAIL=test@fakemail.com` in env causes `run_web_app.py` to auto-set this. The app middleware auto-logs in with this email (no magic link needed). This only works when the env var is set — it is never present in production.

The `/bypass-wp` route provides a secondary dev shortcut: POST with the `BYPASS_WP_CODE` value to auto-login as admin. In production, `BYPASS_WP_CODE` comes from `EXPECTED_KEYS` (must be set in Dokploy) — set it to something strong but it can be shared with the Acme Apparel team if they need emergency access.

### Provisioning New Users

Via the developer tool (CLI):
```bash
python developer_tool.py create-user EMAIL --role admin
```

Via the web UI: `/user-management` (admin only) → "Add User" form.

Via the API: `POST /api/users` with `{"email": "...", "is_admin": false}`.

---

## 18. Credentials & Environment Files

### Files Involved

| File | Purpose | Committed? |
|------|---------|-----------|
| `.env.example` / `.env.template` | Template showing all env vars | Yes |
| `.env` | Local dev overrides | No (gitignored) |
| `config._THIS_IS_<LABEL>_ENV_.sh` | Selects which config class to use | No (gitignored) |

### Required Environment Variables (Production / Dokploy)

Set these in the Dokploy UI under the service's Environment Variables section:

| Variable | Required | Description |
|----------|----------|-------------|
| `ENV_LABEL` | Yes | `PROD`, `DEVKAZMI`, `DEVAJM`, or `DEVSHARED` |
| `BASE_URL` | Yes | Full URL e.g. `https://fabricfusion.example.com/` |
| `FLASK_SECRET_KEY` | Yes | Strong random string for session signing |
| `BYPASS_WP_CODE` | Yes | Dev bypass code (set strong value; empty disables the route) |
| `SMTP_CONFIG_PKD` | Yes | Packed SMTP config: `smtp_server=smtp.mailgun.org\|smtp_port=465\|email_address=noreply@...\|password=<key>` |
| `GEMINI_API_KEY` | Yes | Google Gemini API key |
| `SEGMIND_API_KEY` | No | Segmind API key (only needed if switching to Segmind) |
| `SMTP_HOST` | No | Override for primary SMTP host (default: `host.docker.internal`) |
| `APP_DOMAIN` | Yes (Traefik) | Domain for Traefik routing label e.g. `fabricfusion.example.com` |

### GitHub Secrets (CI/CD)

Set in GitHub repo → Settings → Environments → `dev` and `prod`:

| Secret | Value |
|--------|-------|
| `SSH_HOST` | Azure VM IP / hostname |
| `SSH_USER` | `azureuser` |
| `SSH_PRIVATE_KEY` | SSH private key for VM access |

### Local Dev `.env`

Minimum to get running locally:

```bash
GEMINI_API_KEY=your-key-here
FLASK_SECRET_KEY=any-dev-secret
BYPASS_WP_CODE=dev-bypass
UNSECURED_LOGIN_EMAIL=test@fakemail.com
```

Do not set `SMTP_CONFIG_PKD` in local dev unless testing email delivery.

---

*End of HandoverDocument. Last updated: 2026-09-02.*
