# Data Pipeline Platform

A self-service ETL (Extract, Transform, Load) platform built with Django, Django REST Framework, Celery, and PostgreSQL. It allows teams to define data pipelines from CSV datasets, trigger them manually or on automated Celery Beat cron schedules, and monitor execution metrics with a complete audit trail.

---

## 🚀 High-Level Architecture & Flow

```
   [ CSV Files (data/) ]
             │
             ▼
   [ Pipeline Configuration ]  ── (Admin via Web UI or REST API)
             │
             ├──► Manual Run ──────┐  (Admin / Operator)
             │                     ▼
             └──► Scheduled Run ─► [ Celery Beat & Worker ]
                                   │
                                   ▼
                           [ ETL Engine ]
                     ┌─────────────┼─────────────┐
                     ▼             ▼             ▼
                 Extract       Transform       Load
               (Read CSV)     (Clean Data)   (Insert into PostgreSQL)
                                   │
                                   ▼
                       [ Monitoring & Auditing ]
                     ┌─────────────┴─────────────┐
                     ▼                           ▼
            Pipeline Executions              Audit Logs
            (Status & Row counts)       (User activity & errors)
```

---

## 📁 Project Structure

| Folder / File | Responsibility |
| :--- | :--- |
| **`pipelines/`** | Manages pipeline definitions (`Pipeline`), dataset mappings, REST API (`PipelineViewSet`), cron scheduling services (`services.py`), and tests (`tests.py`, `api_tests.py`). |
| **`etl/`** | Core data engine: `extractor.py` (reads CSV), `transformer.py` (cleans data), `loader.py` (writes to PostgreSQL), `runner.py` (coordinates stages & retries), plus `*_tests.py`. |
| **`executions/`** | Stores execution history (`PipelineExecution`), row counts, errors, Celery background tasks (`tasks.py`), and tests (`tests.py`). |
| **`audit/`** | Records immutable user activity and execution outcomes (`AuditLog`) for compliance and debugging, plus `tests.py`. |
| **`accounts/`** | Handles authentication (Session & JWT), Admin-only user management, RBAC permissions (`permissions.py`), and tests (`tests.py`). |
| **`dashboard/`** | Aggregates platform KPIs (pipeline health, execution counts, avg run duration) via Web UI and REST API, plus `tests.py`. |
| **`templates/`** | Django HTML templates for all modules (`accounts`, `audit`, `dashboard`, `executions`, `pipelines`). |
| **`data/`** | Directory storing raw CSV dataset files used as pipeline sources. |
| **`config/`** | Django project configuration (`settings.py`, `urls.py`, `celery.py`). |
| **`pytest.ini` & `conftest.py`** | Pytest configuration and shared test fixtures (`api_client`, role users, `sample_pipeline`). |

---

## 🔄 How a Pipeline Executes (Step-by-Step)

1. **Trigger**: A run is triggered manually (via Web UI / REST API by an Admin or Operator) or automatically by **Celery Beat** on a cron schedule.
2. **Extract**: `etl/extractor.py` verifies the CSV file in `data/` and loads valid rows into a Pandas DataFrame while capturing malformed rows.
3. **Transform**: `etl/transformer.py` normalizes column names into `snake_case`, drops blank rows, and cleans null/empty values.
4. **Load**: `etl/loader.py` dynamically creates the destination table in PostgreSQL (if it doesn't already exist) and inserts cleaned records row-by-row using parameterized SQL and atomic transactions.
5. **Log & Audit**:
   - `executions/models.py` creates a `PipelineExecution` record tracking rows extracted, added, failed, duration, and attempts.
   - `audit/services.py` writes an `AuditLog` entry documenting the actor (`User` or `System`), action, and row-level error details.

---

## 👥 User Roles & Permissions (RBAC)

* **Admin**: Full platform access (create/edit/delete users, create/edit/delete/schedule/run all pipelines, view all audit logs).
* **Operator**: Can view pipelines, dashboards, and execution history, and **trigger active pipeline runs** (`CanExecutePipeline`). Cannot create, edit, or delete pipelines or view audit logs.
* **Viewer**: Read-only access to view pipelines, dashboards, and execution history.

---

## 🔌 REST API Endpoints

| Endpoint | Methods | Access |
| :--- | :--- | :--- |
| `/api/accounts/login/` & `/api/accounts/token/refresh/` | `POST` | Public (JWT Authentication) |
| `/api/accounts/users/` | `GET`, `POST`, `PATCH`, `DELETE` | Admin only |
| `/api/pipelines/` | `GET` (Auth), `POST`/`PATCH`/`DELETE` (Admin) | Authenticated / Admin |
| `/api/pipelines/<id>/run/` | `POST` | Admin & Operator |
| `/api/executions/` | `GET` (supports `?status=`, `?pipeline=`) | Authenticated |
| `/api/dashboard/stats/` | `GET` | Authenticated |
| `/api/audit/` | `GET` (supports `?action=`, `?user=`) | Admin only (Read-only) |

---

## 🛠️ Quickstart (Running Locally)

### 1. Prerequisites
* Python 3.12+
* PostgreSQL (running on port `5432` with database `data_pipeline_db`)
* Redis (running on port `6379`)

### 2. Setup Virtual Environment & Dependencies
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Database Migration
```bash
python manage.py migrate
```

### 4. Start the Application

Open separate terminals to run each service:

* **Django Web Server**:
  ```bash
  python manage.py runserver
  ```
  Access the web interface at `http://127.0.0.1:8000/`.

* **Celery Worker** (Processes background execution tasks):
  ```bash
  celery -A config worker -l info
  ```

* **Celery Beat** (Dispatches scheduled cron jobs):
  ```bash
  celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
  ```

---

## 🧪 Running Tests (Pytest)

The project uses **`pytest`** and **`pytest-django`** (configured in `pytest.ini` with shared fixtures in `conftest.py`), covering **63 tests** across all modules:

* **Run the full test suite:**
  ```bash
  .venv/bin/pytest -v
  ```
* **Run tests for a specific module or file:**
  ```bash
  .venv/bin/pytest -v etl/
  .venv/bin/pytest -v pipelines/api_tests.py
  ```
* **Filter tests by keyword:**
  ```bash
  .venv/bin/pytest -v -k "admin"
  ```
* **Run with coverage report (if `pytest-cov` is installed):**
  ```bash
  .venv/bin/pytest --cov=accounts --cov=audit --cov=dashboard --cov=etl --cov=executions --cov=pipelines --cov-report=term-missing
  ```
