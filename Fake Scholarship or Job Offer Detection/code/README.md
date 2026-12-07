# FOS Detection - Fake Offer (job / scholarship) Checker

Paste a job or scholarship message (SMS, WhatsApp, e-mail; English, Tamil or Tanglish) and get:
a verdict (**High risk / Suspicious / Low risk**), the exact phrases that look suspicious and why,
and what to do next. Built with **Python, Flask, SQLite, scikit-learn, HTML/CSS/JS**.

## How it works
1. **Red-flag rules** (`app/ml/rules.py`) - 16 transparent rules (asks for a fee / OTP / bank details,
   "no interview 100% guaranteed", cheque-and-vendor story, shortened links, WhatsApp/Telegram-only,
   fake urgency ...). They understand simple negation ("no registration fee"), anti-fraud warnings and
   official-portal fee notices.
2. **Text model** (`app/ml/train.py`) - TF-IDF (1-2 grams) + calibrated Logistic Regression trained on
   15,749 real job postings (EMSCAD) + 89 hand-written short messages. Links, e-mail types, amounts and
   phone numbers are kept as features (the old project deleted them).
3. **Combination** (`app/services.py`) - noisy-OR of both. The model only counts when it is >40% sure, and one weak
   sign can never produce "High risk". If the model file is missing/unreadable the app still works (rules only).

No third-party AI/API is called, so the old hard-coded Gemini key, the retired model names and the
request time-outs are gone.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # set SECRET_KEY
python scripts/download_data.py                        # only needed for re-training (50 MB, CC0)
python -m app.ml.train --final                         # optional: rebuild models/pipeline.joblib (~40 s)
flask --app wsgi run                                   # http://127.0.0.1:5000
pytest                                                 # 32 tests
```
A trained `models/pipeline.joblib` is included. If your scikit-learn version cannot read it, the page
shows "Model not loaded" and keeps working with rules only - run `python -m app.ml.train --final` to rebuild.

## JSON API
```bash
curl -X POST http://127.0.0.1:5000/api/v1/predict \
  -H "Content-Type: application/json" -d '{"text": "Pay Rs 1500 registration fee on UPI to confirm your job..."}'
```
Response: `verdict` (`high|suspicious|low`), `risk_score`, `risk_percent`, `offer_type`, `red_flags[]`
(`id,label,explanation,weight,matched`), `ml`, `model`, `disclaimer`.
Errors are always `{"error": {"code", "message"}}` with 400 / 401 / 413 / 422. Set `API_KEY` to require header `X-API-Key`.
`GET /api/v1/status` and `GET /healthz` for monitoring.

## Measured quality (honest numbers)
| Test | Result |
|---|---|
| EMSCAD 5-fold CV, 15,749 de-duplicated real ads (708 fraud) | LogisticRegression: precision 0.87, recall 0.80, F1 0.84, ROC-AUC 0.986 |
| Same CV, other models | LinearSVC F1 0.84, Random Forest F1 0.65 (recall 0.49), ComplementNB F1 0.59 |
| 89 short seed messages, each scored by a model that never saw it | hybrid 97.8% correct, model alone 93.3% |
| **Unseen hand-written holdout (30 msgs)** | **28/30 correct: 13/15 scams caught, 0/15 genuine flagged** |

The old project showed 100% because it was trained and tested on text generated from about 14 templates.
Treat the holdout as optimistic: the messages were written by the developer who also wrote the rules.
Real-world accuracy will be lower. Full numbers: `models/metrics.json`, also shown on the "How it works" page.

### Known gaps (not tuned away on purpose, so the holdout stays honest)
* "...HR requested to transfer 7,500 for background verification..." - amount without a currency symbol is missed.
* A message that only says "chat on Telegram only, keep your PAN and bank statement ready" scored 30% (just below "Suspicious").
* Long calm messages that avoid every pattern can pass. A "Low risk" result is never proof an offer is genuine.
* Tamil / Tanglish coverage depends on rules + a small seed set; add more real examples to improve it.

## Improving it (most valuable thing you can do)
Add **real** messages (anonymised) to `data/seed_messages.csv` (`text,label,kind,lang` - label `scam` or `genuine`),
run `python -m app.ml.train`, then evaluate on a NEW set you have never looked at:
`python -m app.ml.evaluate --set holdout` (edit/replace `data/challenge_holdout.csv`).
Do not tune rules on the same file you report results from.

## Privacy and security
* Saved checks belong to a random id in the visitor's own cookie; nobody else can open them (tested). Auto-deleted after 30 days; users can delete one or all.
* CSRF protection on all forms, strict Content-Security-Policy (no inline scripts/styles), user text always HTML-escaped,
  request body capped at 64 KB, `SECRET_KEY` mandatory when `APP_ENV=production`, no debug mode.
* No login system, so do not expose `/api/v1` publicly without `API_KEY` and a rate limiter (e.g. your reverse proxy).

## Deploy
`gunicorn wsgi:app` (see `Procfile`). Set `APP_ENV=production`, `SECRET_KEY`, and for persistent history a
`DATABASE_URL` (`pip install psycopg2-binary` for PostgreSQL). On serverless hosts with read-only disk (e.g. Vercel)
SQLite will not persist - use PostgreSQL there.

## Structure
```
app/            Flask app (factory, routes, models, services)
app/ml/         text.py (normalisation) · rules.py (red flags) · model.py (loader) · train.py · evaluate.py · data.py
app/templates/  app/static/   pages, one stylesheet (responsive, light/dark), small JS
data/           seed_messages.csv · challenge_dev.csv · challenge_holdout.csv   (EMSCAD is downloaded)
models/         pipeline.joblib · metrics.json
tests/          rules, API, CSRF, privacy, XSS, error handling
scripts/        download_data.py
```
Data: EMSCAD - Employment Scam Aegean Dataset, University of the Aegean (public, CC0 mirror on Kaggle/GitHub).
