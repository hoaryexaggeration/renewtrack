<!-- Replace YOUR_GITHUB_USER/renewtrack with the real repo path so the badge resolves. -->
[![CI](https://github.com/YOUR_GITHUB_USER/renewtrack/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_GITHUB_USER/renewtrack/actions/workflows/ci.yml)

# RenewTrack

RenewTrack is a small API for a hosting company. It keeps track of each client's
domains, hosting plans and SSL certificates, shows what is about to expire, emails
reminder summaries, and records whether each domain is answering.

Built with Django 5.2, Django REST Framework, PostgreSQL (SQLite for local work and
tests), gunicorn, pytest and ruff.

## Features

- Clients, domains, hosting plans and SSL certificates, all editable through a
  token-authenticated JSON API with 20-row pagination.
- One abstract expiry base class (`days_until_expiry`, `is_expired`, `is_due_within`)
  shared by domains, plans and certificates.
- `/api/renewals/due/?days=N` returns everything expiring inside a window, sorted by
  expiry date, each row carrying its type, name, client and days left. It uses the
  same paginated envelope as the other list endpoints.
- `send_renewal_reminders` emails each client one plain-text summary, never repeats
  a reminder for the same item and window, and supports `--dry-run`.
- `check_uptime` probes domains with `requests`, storing timeouts, SSL errors, DNS
  lookup failures and other connection failures as `is_up=False` with a short fixed
  reason instead of crashing.
- Every domain's probe history at `/api/domains/<id>/uptime/`, newest first.
- Django admin for every model, Docker Compose with PostgreSQL 16, and GitHub
  Actions running lint and tests.

## Setup without Docker

Requires Python 3.12.

```bash
cd renewtrack
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # optional: settings have safe local defaults
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Settings are read from environment variables; export them or load `.env` with your
shell/tooling. With `POSTGRES_HOST` unset the database is SQLite (`db.sqlite3`
next to `manage.py`), which is what local development and the tests use.

## Setup with Docker

```bash
cd renewtrack
cp .env.example .env
docker compose up --build
```

Compose starts PostgreSQL 16 (with a `pg_isready` healthcheck) and the web container.
`entrypoint.sh` waits until the database accepts connections, runs `migrate
--noinput`, then hands over to gunicorn on <http://127.0.0.1:8000>. The web service
sets `POSTGRES_HOST=db`, which is what switches the settings from SQLite to
PostgreSQL.

If host port 8000 is already taken (for example by a local `runserver`), pick
another one: `WEB_PORT=8001 docker compose up --build`.

Gunicorn does not serve static files on its own, so the project uses WhiteNoise:
`entrypoint.sh` runs `collectstatic` into `STATIC_ROOT`, the middleware serves those
files, and with `DJANGO_DEBUG=false` it also gzips and fingerprints them. Locally,
`runserver` keeps serving static files for you.

To run the test suite inside the container:

```bash
docker compose exec web pytest
```

## Authentication

Every API endpoint needs a token. Fetch one, then send it as
`Authorization: Token <token>`.

```bash
curl -s -X POST http://127.0.0.1:8000/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "your-password"}'
# {"token": "9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b"}
```

## Endpoints

| Method | Path | What it does |
|---|---|---|
| POST | `/api/token/` | Exchange username and password for an auth token |
| GET, POST | `/api/clients/` | List (paginated, 20 per page) or create clients |
| GET, PUT, PATCH, DELETE | `/api/clients/<id>/` | Read, update or delete one client |
| GET, POST | `/api/domains/` | List or create domains; accepts `?client=<id>` and `?expires_before=<YYYY-MM-DD>` |
| GET, PUT, PATCH, DELETE | `/api/domains/<id>/` | Read, update or delete one domain |
| GET | `/api/domains/<id>/uptime/` | Uptime checks for that domain, newest first (paginated) |
| GET, POST | `/api/hosting-plans/` | List or create plans; accepts `?client=<id>` and `?expires_before=<YYYY-MM-DD>` |
| GET, PUT, PATCH, DELETE | `/api/hosting-plans/<id>/` | Read, update or delete one plan |
| GET, POST | `/api/ssl-certificates/` | List or create certificates |
| GET, PUT, PATCH, DELETE | `/api/ssl-certificates/<id>/` | Read, update or delete one certificate |
| GET | `/api/renewals/due/?days=30` | Domains, plans and certificates expiring within `days` (default 30, allowed 0–3650), sorted by expiry (paginated) |
| GET | `/api/domains/availability/?domain=example.com` | Whether a domain name is already registered: `registered`, `available` or `unknown` |

Dates are ISO `YYYY-MM-DD`. Money is returned as a string to avoid binary float
rounding.

Every list response, including `/api/renewals/due/` and
`/api/domains/<id>/uptime/`, uses DRF's page-number pagination:

```json
{
  "count": 3,
  "next": null,
  "previous": null,
  "results": [{"item_type": "domain", "name": "acme.example", "days_left": 7}]
}
```

Use `?page=2` to read further pages.

## Example curl commands

Set your token once:

```bash
TOKEN="paste-the-token-here"
```

Create a client:

```bash
curl -s -X POST http://127.0.0.1:8000/api/clients/ \
  -H "Authorization: Token $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "Acme Ltd", "email": "ops@acme.example", "phone": "+254700000000"}'
```

Create a domain for client 1:

```bash
curl -s -X POST http://127.0.0.1:8000/api/domains/ \
  -H "Authorization: Token $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"client": 1, "name": "acme.example", "registrar": "Example Registrar",
       "auto_renew": false, "expires_on": "2026-12-31"}'
```

List domains expiring before a date:

```bash
curl -s "http://127.0.0.1:8000/api/domains/?client=1&expires_before=2027-01-01" \
  -H "Authorization: Token $TOKEN"
```

What is due in the next 30 days:

```bash
curl -s "http://127.0.0.1:8000/api/renewals/due/?days=30" \
  -H "Authorization: Token $TOKEN"
```

Uptime history for domain 1:

```bash
curl -s "http://127.0.0.1:8000/api/domains/1/uptime/" \
  -H "Authorization: Token $TOKEN"
```

Without a token the list endpoints answer `401`, for example:

```bash
curl -i http://127.0.0.1:8000/api/clients/
```

## Management commands

Email clients whose items expire in 30 or 7 days:

```bash
python manage.py send_renewal_reminders --days 30 --days 7
```

Add `--dry-run` to list the addresses that would be emailed without sending or
recording anything. Windows must be positive whole numbers. Reminders already
recorded for the same item and window are skipped, so the command is safe to run
daily (for example from cron).

Probe every tracked domain:

```bash
python manage.py check_uptime --timeout 10
python manage.py check_uptime --timeout 5 --domain acme.example
```

Fill an empty database with demo clients, domains, plans, certificates and uptime
history (safe to run more than once, creates nothing on a second run):

```bash
python manage.py seed_demo_data
```

Timeouts, SSL failures, DNS lookup failures and refused connections are stored as
`is_up=False` with a short reason (`Timed out`, `SSL certificate error`,
`DNS lookup failed`, `Connection failed`), and the command keeps going. `--timeout`
must be a finite number greater than zero.

Check whether a name is still free before you buy it:

```bash
python manage.py domain_status example.com
# example.com: REGISTERED (active)
python manage.py domain_status a-name-nobody-owns-yet.com
# a-name-nobody-owns-yet.com: AVAILABLE (No registration record found.)
```

The lookup uses RDAP - the registries' free, public HTTPS version of WHOIS - so it
needs no API key. The same check is available to API clients as
`GET /api/domains/availability/?domain=example.com`, which answers
`{"domain": "example.com", "status": "registered", "detail": "active"}`.
`status` is `registered`, `available` or `unknown`; `unknown` means the registry
could not be reached, so the name was *not* proven free. Tracked domains are left
untouched by the check - nothing is written to the database.

## Tests and linting

```bash
pytest                  # 85% coverage minimum is enforced by pyproject.toml
ruff check .
ruff format --check .
```

Tests run on SQLite, never touch the network (`responses` intercepts `requests`) and
never depend on the real date: expiry logic takes an explicit `today`. GitHub Actions
runs `ruff check`, `ruff format --check` and `pytest` on Python 3.12 for every push and
pull request (see `.github/workflows/ci.yml`).

## Design decisions

- **One definition of "due".** `tracker/services/renewals.py` owns the queries;
  the API view and the reminder command both call it, so they can never disagree
  about what expires. Reminder windows are filtered out of the same result.
- **A window means "expires in exactly N days".** That is what makes the unique
  constraint on `ReminderLog (item_type, item_id, days_before)` meaningful: running
  the command daily sends one reminder per item per window instead of every day.
- **Business logic lives in services, views stay thin.** Views parse the request and
  serialise a response; email rendering, deduplication and HTTP probing are plain
  functions that tests can call directly.
- **SQLite by default, PostgreSQL when told.** `POSTGRES_HOST` is the single switch,
  so a fresh clone runs with no services while Compose uses the real database.
- **Failures are data, not exceptions.** A dead domain still produces an
  `UptimeCheck` row with `is_up=False` and the reason, which is what a hosting
  company actually needs to look at later.
- **Availability is three-valued.** `registered`, `available` and `unknown` are kept
  apart because a timeout must never be sold to a customer as a free domain name.

## Troubleshooting

**`no such table: auth_user` from `createsuperuser`.** Migrations have not been
applied yet, so `createsuperuser` cannot even check which usernames are taken. The
commands in [Setup without Docker](#setup-without-docker) are ordered for this:

```bash
python manage.py migrate
python manage.py createsuperuser
```

If you ran `createsuperuser` first it may have left an empty `db.sqlite3` behind.
That is harmless — `migrate` fills the file in. To start over completely, delete it
first: `rm db.sqlite3 && python manage.py migrate`.

**`The command 'docker' could not be found in this WSL 2 distro`.** Docker Desktop
is installed but its WSL integration is off for the distro you are typing in, so the
CLI is not on `PATH`. Either enable it (Docker Desktop → Settings → Resources → WSL
Integration → switch on your distro → Apply & Restart, then reopen the terminal and
check `docker --version`), or use the SQLite path in
[Setup without Docker](#setup-without-docker), which needs no Docker at all.

**`django.db.utils.OperationalError` when `POSTGRES_HOST` is set.** The PostgreSQL
variables from `.env.example` must point at a database that exists and accepts the
credentials; under Compose the host is the `db` service, which `docker-compose.yml`
already sets.
