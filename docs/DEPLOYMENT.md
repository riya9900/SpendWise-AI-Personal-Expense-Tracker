# Putting SpendWise AI online

There are two separate things you can deploy. Keep them as two separate services.

| | Private app | Public demo |
| --- | --- | --- |
| Start command | `python serve.py` | `python serve.py --demo` |
| Records | Yours | Invented, rebuilt at every start |
| Login | Compulsory | None; nothing can be changed |
| Persistent disk | Required | Not needed |
| AI assistant and API key | Optional | Switched off; never give it a key |

## What the host must provide

- HTTPS, with HTTP redirected to HTTPS, through a proxy in front of the app.
- Python 3.12 or newer (`.python-version` asks for 3.14).
- About 512 MB of memory or more (not load tested).
- Private app only: **one** instance with a **persistent disk** that is encrypted at
  rest. SQLite must not be shared between instances or kept on a network share.

## Server

`serve.py` runs [Waitress](https://docs.pylonsproject.org/projects/waitress/) with 4
threads, a 64 KB request limit and no server banner. The app redirects HTTP, sends
HSTS and uses `ProxyFix` to read the visitor's address from your proxy.

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements.txt && python -m ml.train` |
| Start command | `python serve.py` (demo: `python serve.py --demo`) |
| Health check path | `/healthz` |

## Environment variables

### Private app

| Variable | Required | Value |
| --- | --- | --- |
| `SPENDWISE_PASSWORD_HASH` | Yes | From `python -m flask --app app make-login` |
| `SPENDWISE_SECRET_KEY` | Yes | From the same command |
| `SPENDWISE_ALLOWED_HOSTS` | Yes | Exact names, e.g. `your-app.onrender.com` (no `https://`) |
| `SPENDWISE_DATA_DIR` | Yes | The disk's folder, e.g. `/var/data`; it must already exist |
| `SPENDWISE_BIND` | On most hosts | `0.0.0.0` (default is `127.0.0.1`) |
| `PORT` | Usually set by the host | Default 8000 |
| `SPENDWISE_TRUSTED_PROXIES` | No | 1 to 3, default 1 (see below) |
| `SPENDWISE_ENV` | Recommended | `production`, so terminal commands are checked too |
| `SPENDWISE_BACKUP_HOURS` / `_KEEP` | No | Default 24 and 14; hours `0` switches it off |
| `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_DATA_CONSENT` | For the assistant | See the README |
| `AI_BASE_URL`, `AI_TIMEOUT_SECONDS`, `AI_MAX_TOKENS` | No | |

Use a **new** password and secret key for the server, not the ones on your laptop.
Type secrets only into the host's environment settings.

### Public demo

`SPENDWISE_BIND=0.0.0.0` and `SPENDWISE_TRUSTED_PROXIES=1`. Nothing else, and no
secrets. It does not read settings files.

## Example: Render

Render provides HTTPS and redirects HTTP. A persistent disk needs a **paid** web
service; free services lose their files, which suits only the demo. Check current
prices at <https://render.com/pricing>.

- **Private:** paid web service, add a disk mounted at `/var/data`, set the
  variables above. Disks get a daily snapshot kept for seven days
  ([Render disks](https://render.com/docs/disks)).
- **Demo:** free web service with the demo start command. It may sleep when idle.

Any host that meets the requirements above can be used instead.

## Check after the first deploy

1. `http://` address moves to `https://`.
2. A private window sees only the login page, and `/api/transactions` says to log in.
3. Type one wrong password and read the service log. The address shown must be
   **your** public IP address. If it is an internal or proxy address, raise
   `SPENDWISE_TRUSTED_PROXIES` by one and check again.
4. Add a test record, redeploy, and confirm it is still there. Then delete it.
5. Make a backup and copy it off the server.

The first start creates an empty database and says so in the log. If you expected
records and see that message, stop and check the disk.

## Never upload

`.gitignore` excludes settings files, databases, backups, exports, logs, `instance/`
and trained models. Before the first push, run `git status --ignored` and check
the list of files to be committed.
