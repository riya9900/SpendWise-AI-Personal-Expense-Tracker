# Architecture

```
Browser (HTML, CSS, JavaScript, Chart.js)
   |  JSON over HTTP
app/security.py      who may call; protective headers (runs before every request)
   |
app/routes/          read the request, check it, send the reply
   |
app/services/        SQL, totals, insight rules, assistant and its tools
   |                      |
SQLite (instance/)       ml/  (categorisation, unusual spending, forecasting)
                          |
                 app/services/llm.py -> your AI provider (optional)
```

| Folder or file | Holds |
| --- | --- |
| `app/__init__.py` | `create_app()`, the application factory |
| `app/config.py`, `app/env_file.py` | Settings; secrets come from outside the code |
| `app/security.py`, `app/auth_store.py` | Access control, headers, login limits, sessions |
| `app/production.py`, `serve.py` | Compulsory online settings; the Waitress server |
| `app/backups.py`, `app/commands.py` | Backup, restore and other commands |
| `app/demo.py` | The read-only public demo with invented data |
| `app/routes/` | One blueprint per topic |
| `app/services/` | Business logic and the queries on your records |
| `app/templates/`, `app/static/` | Pages, styles and scripts (no build step) |
| `ml/` | Plain Python that takes records and returns results; it never touches Flask |
| `tests/` | pytest; `test_browser.py` needs Playwright |

## Database

Two tables, defined in `app/schema.sql`.

| `categories` | `transactions` |
| --- | --- |
| `id`, `name`, `type` (income or expense) | `id`, `type`, `amount_paise`, `category_id`, `description`, `txn_date`, `payment_method`, `category_source`, `created_at`, `updated_at` |

- Money is a whole number of **paise** (`25050` is ₹250.50), so sums are exact.
- The database itself rejects amounts that are not positive integers, impossible
  dates, and a category whose type differs from the transaction's.
- Each request opens one connection and closes it afterwards.
- `category_source` is reserved: it is stored as `user`.

Login attempts and the session counter are in a second small database, `auth.db`,
next to the records.

## Dependency versions

`requirements.in` lists what the app uses. `requirements.txt` is made from it and
fixes every version and download checksum. To update on purpose:

```powershell
python -m pip install uv
uv pip compile requirements.in --universal --python-version 3.12 --generate-hashes --upgrade -o requirements.txt
```

Do the same for `requirements-dev.in`, then run the tests and train the model again.
