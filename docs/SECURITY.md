# Security and privacy

## Two modes

**Local mode (default).** No login. The app answers only requests that come from
this computer, are addressed to `127.0.0.1`, `localhost` or `::1`, and carry no
proxy headers. This blocks other devices and "DNS rebinding" websites. It does not
protect you from other programs or people using your Windows account.

**Login mode.** Switched on by a password hash. Every page and API then needs a
session.

```powershell
python -m flask --app app make-login
```

Paste the two printed lines into `%USERPROFILE%\.spendwise.env` and restart.

| Variable | Meaning |
| --- | --- |
| `SPENDWISE_PASSWORD_HASH` | Salted scrypt hash, never the password itself |
| `SPENDWISE_SECRET_KEY` | 32+ random characters that sign the login cookie |
| `SPENDWISE_ALLOWED_HOSTS` | Your domain names, comma separated (recommended online) |

To switch login off (on your own computer only), remove the first line.

**Sessions** end after 12 idle hours, and always after 7 days. Logging out ends
every session, including copies of a cookie. Cookies are HttpOnly, SameSite=Strict
and Secure; in production their names start with `__Host-`.

**Wrong passwords**, counted over 15 minutes and kept in `auth.db` so a restart does
not reset them:

| Who | Limit |
| --- | --- |
| One address (IPv6: one /64 block) that has never logged in | 5 |
| All such new browsers together | 50 |
| A browser that has logged in before (90 days) | its own 5 |

A lock always ends by itself. A stranger can temporarily stop **new** browsers from
logging in, but not the one you normally use. To clear the counts:
`python -m flask --app app clear-login-limits`. To log everyone out:
`python -m flask --app app end-sessions`.

## Protections

| Risk | Protection |
| --- | --- |
| SQL injection | Values always go through placeholders |
| Cross-site scripting | Text is inserted with `textContent` or auto-escaped templates; Content-Security-Policy |
| Cross-site requests | JSON-only writes, Origin check, SameSite cookie, form tokens for login and logout |
| Framing (clickjacking) | `frame-ancestors 'none'` |
| Cached financial pages | `Cache-Control: no-store` |
| CSV formulas | Risky text gets a leading apostrophe |
| Error leaks | Server errors give one generic message |
| Prompt injection | Record text is labelled as data; tools are read-only and fixed |
| AI writing data | SQLite refuses writes while a tool runs |
| Secrets in Git | `.gitignore` covers settings files, databases, backups, exports, logs |

## Where your data is

- `instance/spendwise.db`, **not encrypted**. The project is inside OneDrive, so
  the database and backups are synced to your Microsoft account. To keep them on
  this laptop only, move the project outside OneDrive.
- Secrets: `%USERPROFILE%\.spendwise.env`, plain text, outside the project.
- The AI assistant sends questions and relevant figures to your provider. See the
  [assistant guide](AI_ASSISTANT_LEARNING_GUIDE.md).
- The terminal log shows addresses, including search words (`?q=...`). Do not
  share or publish it without checking.

## Back up and restore

```powershell
python -m flask --app app backup-db
python -m flask --app app restore-db instance\backups\FILE.db
```

A backup is checked after it is written. Restore checks the file, asks first, and
saves your current records as `...-before-restore-...db`. The production server
also makes a daily automatic backup and keeps 14.

Backups on the same disk do not survive losing that disk or account. Copy one
somewhere else regularly, and try a restore before you need it.

## Putting it online

Follow [DEPLOYMENT.md](DEPLOYMENT.md). `python run.py` is for your own computer
only. It is built for **one person**: everyone with the password sees the same
records. The category model is a `joblib` file, which can run code when loaded, so
use only one you trained yourself.
