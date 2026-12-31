# SpendWise AI

A personal expense tracker in Indian rupees with machine learning, forecasting,
plain-language insights and an optional AI assistant. Built for **one person on
their own computer**.

![Dashboard with invented practice data](docs/screenshots/dashboard.png)

*All screenshots show invented practice data.*

## Features

| Area | What you get |
| --- | --- |
| Transactions | Add, edit, delete, search, filter, CSV export |
| Dashboard | Totals, savings rate, comparisons and charts |
| Category suggestions | TF-IDF + Logistic Regression |
| Unusual spending | Isolation Forest, with a stated reason |
| Forecast | Next month's expenses, tested in time order |
| Insights | Rule-based observations with their periods |
| Assistant | Questions answered through read-only tools (optional) |
| Security | This-computer-only by default, login, backups |
| Online use | Production server and a read-only public demo |

| Transactions | Phone |
| --- | --- |
| ![Transactions page](docs/screenshots/transactions.png) | ![Phone layout](docs/screenshots/mobile.png) |

![Forecast section](docs/screenshots/forecast.png)

## Technology

Python, Flask, SQLite, Pandas, NumPy, scikit-learn, HTML, CSS, JavaScript and
Chart.js. No front-end build step. Tests use pytest and Playwright.
How the parts fit: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Install on Windows (PowerShell)

You need Python 3.12 or newer (tested with 3.14) from <https://www.python.org>. Open the project folder, then:

```powershell
py -m venv "$env:USERPROFILE\.venvs\spendwise"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
& "$env:USERPROFILE\.venvs\spendwise\Scripts\Activate.ps1"
python -m pip install -r requirements.txt
python -m flask --app app init-db
python -m ml.train
python run.py
```

Open <http://127.0.0.1:5000>. Press Ctrl+C to stop.

### Every time after that

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
& "$env:USERPROFILE\.venvs\spendwise\Scripts\Activate.ps1"
python run.py
```

### Try it with invented data

`python run_practice.py` (unusual spending), or add `forecast`, `insights` or
`assistant`, then open <http://127.0.0.1:5001>. Your real database is not opened.

## Settings and secrets

No settings are needed to use the app. The optional ones go in
`%USERPROFILE%\.spendwise.env`, outside the project, so they are never uploaded to
GitHub or OneDrive:

- `AI_...` for the assistant (see [AI assistant](#ai-assistant)).
- `SPENDWISE_...` for an optional login (see [docs/SECURITY.md](docs/SECURITY.md)).

[.env.example](.env.example) lists them with placeholders.

## Back up your data

```powershell
python -m flask --app app backup-db
```

The copy goes to `instance\backups\`. How to restore it:
[docs/SECURITY.md](docs/SECURITY.md#back-up-and-restore).

## How the figures work

- Money is added up as whole paise, so there are no rounding errors.
- Savings rate = net balance / income. It is not shown when income is zero.
- A whole month is compared with the month before; a custom range with the same
  number of days just before it.
- In the CSV, text starting with `=`, `+`, `-` or `@` gets a leading apostrophe so
  a spreadsheet does not run it as a formula.
- Charts use Chart.js (MIT licence), saved in `app/static/vendor/`; no internet needed.

## Category suggestions (machine learning)

Beginner explanation: [docs/ML_LEARNING_GUIDE.md](docs/ML_LEARNING_GUIDE.md).

### Architecture

```
ml/data/expense_descriptions.csv
  -> ml/data_preparation.py  (clean, validate, remove duplicates)
  -> ml/train.py             (TF-IDF + Logistic Regression, evaluate, save)
  -> ml/models/              (model and metrics.json, created by you)
  -> ml/predict.py           (load, predict, confidence threshold)
  -> app/routes/suggestions.py -> app/static/js/suggest.js
```

### Train

```powershell
python -m ml.train
```

Run it once before using suggestions, and again after changing the CSV. A running
app picks up the new model. Without a model, everything else works as before.

### Dataset

An **initial, illustrative** set written for this project (no real financial
records). 716 examples after cleaning, in 596 groups of spelling variants:
Food 79, Transport 78, Shopping 75, Groceries 72, Bills and Utilities 71, Rent 70,
Entertainment 69, Health 68, Other 68, Education 66. Expense categories only.

### Evaluation (144 test examples; your numbers may differ slightly)

| Measure | Value |
| --- | --- |
| Accuracy | 70.8% |
| Macro precision / recall / F1 | 0.72 / 0.71 / 0.71 |
| Confidence threshold | 60% |
| Examples given a suggestion | 61.1% |
| Correct among those | 86.4% |

Best category: Rent (F1 0.92). Weakest: Other (0.44) and Shopping (0.59).
`python -m ml.train` prints the full table and confusion matrix.

The test model learned from 572 examples; the saved model then learns from all 716,
so these figures describe the method rather than that exact file.

### Limitations

- Small, hand-written dataset: real descriptions will differ and accuracy on your
  own spending is unmeasured.
- English letters only. Hindi or other scripts get no suggestion.
- Unfamiliar shop names usually give "not sure".
- Familiar phrases from the dataset score very high; that is memory, not proof.
- The app does not learn from your corrections.

## Unusual spending

Beginner explanation: [docs/ANOMALY_LEARNING_GUIDE.md](docs/ANOMALY_LEARNING_GUIDE.md).

The Dashboard lists unusual expenses in the selected period. An Isolation Forest
is built from all your expenses on each request (nothing to train or save; income
is ignored). An item needs a score above 0.60 and a checkable reason. It needs at
least 30 expenses on 14 different days. The app only reads your data.

`status` is `ok` or `insufficient_data`; each entry in `anomalies` has the
transaction fields plus `score` and `reasons`.

"Unusual" does not mean wrong or fraudulent.

## Forecasting

Beginner explanation: [docs/FORECASTING_LEARNING_GUIDE.md](docs/FORECASTING_LEARNING_GUIDE.md).

Forecasts next calendar month's total expenses from finished months only. Needs 3
months with records; compares methods from about 10, and tries a linear trend
from about 13. Methods are tested in time order and reported as MAE (average error
in rupees). Category forecasts need 6 months. Nothing is saved or changed.

Try it on invented data: `python run_practice.py forecast`, then open
http://127.0.0.1:5001.

## Smart Financial Insights

Beginner explanation: [docs/SMART_INSIGHTS_LEARNING_GUIDE.md](docs/SMART_INSIGHTS_LEARNING_GUIDE.md).

Plain rules (not machine learning, not financial advice) applied to your records:
spending and category changes, highest category, savings rate, daily average and
usual month. The dashboard shows the month in which the chosen period ends. A
month in progress is compared with the same days of the month before.

Try it on invented data: `python run_practice.py insights`, open
<http://127.0.0.1:5001> and choose **Previous month**.

## AI assistant

Beginner explanation: [docs/AI_ASSISTANT_LEARNING_GUIDE.md](docs/AI_ASSISTANT_LEARNING_GUIDE.md).

**Privacy:** when you use it, your question, the recent conversation and the
records needed to answer (totals, and sometimes a few transactions with their
descriptions) are sent to the provider you configure. It is off until you set it
up, and it can only read.

### Set it up

1. Create a key. The default suggestion is Groq (<https://console.groq.com/keys>).
   Its documentation says requests are not retained by default, though they may be
   logged for up to 30 days for reliability or abuse checks; "Zero Data Retention"
   under Data Controls turns that off. Gemini and OpenAI also work. On Gemini's
   unpaid tier Google may use your content to improve its products, with human
   review, so do not use that tier for real financial records.
2. Run `notepad "$env:USERPROFILE\.spendwise.env"` and paste the lines from
   `.env.example`. Fill in your key and set `AI_DATA_CONSENT=yes`.
3. Try invented data first: `python run_practice.py assistant`, then open
   <http://127.0.0.1:5001/assistant>.
4. Restart the app after changing settings.

| Variable | Meaning |
| --- | --- |
| `AI_PROVIDER` | `groq`, `gemini`, `openai` or `custom` |
| `AI_API_KEY` | Your secret key |
| `AI_MODEL` | A model that supports tool calling |
| `AI_DATA_CONSENT` | `yes` to allow sending data |
| `AI_BASE_URL` | Only for `custom` (https, or http on this computer) |
| `AI_TIMEOUT_SECONDS`, `AI_MAX_TOKENS` | Optional; default 30 and 1200 |

Limits: 500 characters per question, 8 questions a minute and 100 a day.

## Testing

```powershell
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest
```

The first two lines are only for the browser tests; without them
`tests/test_browser.py` is skipped. No test calls a real AI service or reads your
real database or settings.

## Documentation

- [API](docs/API.md)
- [Architecture and database](docs/ARCHITECTURE.md)
- [Security, privacy and backups](docs/SECURITY.md)
- [Putting it online](docs/DEPLOYMENT.md)
- Learning guides: [categorisation](docs/ML_LEARNING_GUIDE.md),
  [unusual spending](docs/ANOMALY_LEARNING_GUIDE.md),
  [forecasting](docs/FORECASTING_LEARNING_GUIDE.md),
  [insights](docs/SMART_INSIGHTS_LEARNING_GUIDE.md),
  [AI assistant](docs/AI_ASSISTANT_LEARNING_GUIDE.md)

## Security and privacy

By default only this computer can use the app, and there is no password. The
database is not encrypted by the app and, inside OneDrive, is synced. To put it
online, follow [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): login and HTTPS are then
compulsory. To show it to other people, use the demo, never your own records:
`python serve.py --demo`, then open <http://127.0.0.1:8000>.

## Known limitations

- One user; no separate accounts, recurring entries, budgets or bank import.
- Rupees only. Category suggestions understand English letters only.
- The category model learned from a small hand-written dataset; its accuracy on
  your own spending has not been measured.
- Forecasts and unusual-spending flags are estimates that need enough history.
- The AI assistant can be wrong; check important figures on the Dashboard.
- Charts show ₹0 for months with no records.
- Not tested with screen readers, Firefox, Safari or a physical phone.
