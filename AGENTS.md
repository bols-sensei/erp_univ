# Repository Guidelines

## Project Structure & Modules

`app/main.py` assembles the FastAPI application. Shared authentication, configuration, database, and module contracts live in `app/core/`; feature modules live in `app/modules/` (currently `presence` and `paiements`). Keep module-specific routers, models, and schemas inside their module. Modules should depend on `app.core`, not import other modules; cross-module references use shared core contracts. Alembic migrations are in `migrations/versions/`. The static PWA is in `frontend/` (`js/`, `css/`, `assets/`). Integration and browser smoke checks are in `tests/`; maintenance and bootstrap scripts are in `scripts/`.

## Build, Test & Development

- `pip install -r requirements.txt` installs backend dependencies.
- `alembic upgrade head` applies database migrations; configure PostgreSQL and `DATABASE_URL` first.
- `uvicorn app.main:app --reload` runs the local API and serves the frontend; API docs are at `/api/docs`.
- `python -m tests.test_gestion`, `python -m tests.test_flux_noyau`, and `python -m tests.test_presence` run backend integration checks. `tests.test_paiements` and `tests.test_planning_avance` cover those features. These tests require PostgreSQL; the README warns that some integration runs reset the configured database.
- `npm install && npm run build:css` rebuilds the committed Tailwind stylesheet after changing frontend utility classes. Frontend smoke scripts require a running backend; see `README.md` for setup.

## Style & Naming

Follow nearby code conventions: Python modules and functions use `snake_case`, classes use `PascalCase`, and frontend files use the existing naming pattern. Use four spaces in Python and keep async database access explicit; relationships use eager loading where needed. Prefix each module's tables with its module name (`presence_`, `paiements_`). Keep frontend code in vanilla ES modules and regenerate `frontend/css/tailwind.css` when adding Tailwind classes.

## Tests & Changes

Name Python checks `test_*.py` and browser checks `frontend_smoke_*.mjs`. Run the narrow relevant check after a change, with PostgreSQL configured as required. No formatter, linter, coverage threshold, or commit-message convention is established in the repository; match adjacent code and write clear, imperative commit subjects. Pull requests should explain the behavior change, list database or configuration impacts, and include test commands and results. Add screenshots for visible frontend changes.

## Configuration & Security

Use `.env.example` as the template for local configuration; never commit `.env`, credentials, or production secrets. Use migrations for schema changes and review configuration defaults in `app/core/config.py`. Production deployments require strong secrets and HTTPS for camera and location features.
