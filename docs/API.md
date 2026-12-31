# API

All replies are JSON except the CSV download. Errors look like
`{"error": "...", "details": {"field": "..."}}` (`details` only for invalid input).
Writes need `Content-Type: application/json`. In login mode every address needs a
session (401 otherwise); in local mode only this computer is answered (403 otherwise).

| Method and address | Does |
| --- | --- |
| `GET /api/categories` | List categories |
| `GET /api/transactions` | List; filters: `q`, `type`, `category_id`, `start_date`, `end_date`, `min_amount`, `max_amount` |
| `POST /api/transactions` | Add |
| `GET /api/transactions/<id>` | View one |
| `PUT /api/transactions/<id>` | Replace one |
| `DELETE /api/transactions/<id>` | Delete one |
| `GET /api/analytics/summary?start_date=&end_date=` | Totals, savings rate, comparison (no dates: this month) |
| `GET /api/analytics/categories?start_date=&end_date=` | Expenses by category |
| `GET /api/analytics/monthly?end_month=YYYY-MM&months=12` | Income and expense per month (1 to 24) |
| `GET /api/export/csv` | Download CSV; same filters as the list |
| `POST /api/ml/predict-category` | Suggest an expense category for a description |
| `GET /api/anomalies?start_date=&end_date=` | Unusual expenses with scores and reasons (dates optional) |
| `GET /api/forecast?end_month=YYYY-MM` | Next month's expense forecast (option: pretend later data is unknown) |
| `GET /api/insights?month=YYYY-MM` | Insight cards for a month (default: this month) |
| `GET /api/assistant/status` | Whether the assistant is set up (never shows the key) |
| `POST /api/assistant/chat` | Ask a question: `{"consent": true, "messages": [...]}` |
| `GET /api/health` | App and database status |
| `GET /healthz` | Says `ok` or `error`; no login, no data (for the host) |

## Fields

`type`, `amount` (rupees), `category_id` and `date` (YYYY-MM-DD) are required.
`description` (200 characters) and `payment_method` (30) are optional.

## Category suggestion

`POST /api/ml/predict-category` with `{"description": "Dominos pizza order"}` returns
`category`, `category_id`, `confidence`, `suggestion_available`, `reason`
(`ok`, `low_confidence`, `unknown_words`), `threshold` and `top_guesses`.
Below the threshold `category` is null. 503 means there is no usable model.

## Status codes

200, 201 created, 400 invalid input, 401 not logged in, 403 refused, 404 not found,
405 wrong method, 413 body over 16 KB, 415 not JSON, 429 too many requests,
500 server error, 502/504 AI provider problem, 503 model or assistant unavailable.

In production, plain HTTP reads are redirected (308) to HTTPS and writes are refused.
A 429 from login has a `Retry-After` header. The public demo answers 403 to anything
that would change data.
