# 🛡️ Fake Scholarship & Job Offer Detection System

An intelligent, explainable web application that helps users identify potentially fraudulent job offers and scholarship messages using **Machine Learning and rule-based analysis**.

The system analyses suspicious phrases, payment requests, fake recruitment promises, phishing links, and other common fraud indicators to provide a risk assessment with understandable explanations.

It supports English, Tamil, and Tanglish messages.

---

## 📸 Application Screenshots

### 1. Home Page
The main interface where users can paste a job or scholarship message for analysis.

![Home Page](output/Home-page.png)

### 2. Detection Result – Scam
Displays a high-risk verdict with detected warning signs and recommended safety actions.

![Scam Detection Result](output/Result-scam.png)

### 3. Detection Result – Suspicious
Highlights messages that contain warning signs and require additional verification.

![Suspicious Detection Result](output/Result-suspicious.png)

### 4. Detection Result – Genuine-style Message
Shows a low-risk result when no major scam patterns are detected. A low-risk result is not proof that an offer is genuine.

![Genuine-style Result](output/Result-genuine.png)

### 5. History Page
Allows users to review their previously saved analyses.

![History Page](output/History-page.png)

### 6. About Page
Explains the detection methodology, machine-learning approach, and evaluation information.

![About Page](output/About-page.png)

---

## ✨ Key Features

- **Hybrid Detection Engine:** Combines machine-learning predictions with explainable fraud-detection rules.
- **Job & Scholarship Analysis:** Analyses recruitment messages, internship offers, scholarship notifications, and education-related offers.
- **Explainable Results:** Displays suspicious phrases and explains why they were flagged.
- **Risk Classification:** Categorises results into High Risk, Suspicious, and Low Risk.
- **Multilingual Patterns:** Includes English, Tamil, and Tanglish detection patterns.
- **Message Highlighting:** Highlights detected warning phrases in the submitted message.
- **Analysis History:** Allows users to save, view, and delete previous analyses.
- **JSON API:** Provides an endpoint for external applications to request message analysis.
- **Privacy & Security:** Includes CSRF protection, HTML escaping, request-size limits, and browser-specific history.

---

## 🧠 How It Works

The application uses two complementary detection mechanisms.

### 1. Rule-Based Detection

The rule engine checks messages against 16 explainable fraud indicators, including:

- Upfront registration or processing fees
- Refundable deposit promises
- UPI and suspicious payment requests
- Aadhaar, PAN, and bank-detail requests
- OTP requests
- Guaranteed selection without interviews or examinations
- Unrealistic salary promises
- Task-based job scams
- Artificial urgency and limited-seat claims
- WhatsApp or Telegram-only communication
- Suspicious email addresses and shortened links
- Phishing-style verification links
- Unsolicited lottery or scholarship claims
- Cheque and equipment-purchase scams

Each detected rule includes an explanation and the matching text.

### 2. Machine Learning Detection

The text-classification model uses:

- TF-IDF feature extraction
- Unigrams and bigrams
- Logistic Regression
- Sigmoid probability calibration

The model is trained using the Employment Scam Aegean Dataset (EMSCAD), together with a small collection of manually written short messages.

Links, email types, phone numbers, and monetary amounts are converted into informative tokens rather than simply discarded.

### 3. Hybrid Risk Scoring

The rule-based score and machine-learning probability are combined using a confidence-gated noisy-OR approach.

The machine-learning contribution is ignored when its probability is below 40%.

| Risk Score | Classification |
|---|---|
| 0%–34% | Low Risk |
| 35%–64% | Suspicious |
| 65%–100% | High Risk |

A single weak warning sign cannot independently produce a high-risk verdict.

---

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Backend Framework | Flask |
| Machine Learning | Scikit-learn |
| Feature Extraction | TF-IDF |
| Classification | Logistic Regression |
| Database | SQLite / PostgreSQL |
| Frontend | HTML5, CSS3, JavaScript |
| Templates | Jinja2 |
| API | Flask JSON API |
| Testing | Pytest |
| Deployment Server | Gunicorn |

---

## 📂 Project Structure

```text
Fake Scholarship or Job Offer Detection/
│
├── README.md
│
├── code/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── routes.py
│   │   ├── services.py
│   │   ├── models.py
│   │   ├── extensions.py
│   │   │
│   │   ├── ml/
│   │   │   ├── rules.py
│   │   │   ├── text.py
│   │   │   ├── model.py
│   │   │   ├── train.py
│   │   │   ├── data.py
│   │   │   └── evaluate.py
│   │   │
│   │   ├── templates/
│   │   └── static/
│   │
│   ├── data/
│   ├── models/
│   ├── scripts/
│   ├── tests/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── Procfile
│   └── wsgi.py
│
└── output/
    ├── Home-page.png
    ├── Result-scam.png
    ├── Result-suspicious.png
    ├── Result-genuine.png
    ├── History-page.png
    └── About-page.png
```

---

## 🚀 Installation & Setup

### Prerequisites

- Python 3.10 or later
- pip
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/rkvm9908/Python_projects.git
```

### 2. Navigate to the Project

```bash
cd "Python_projects/Fake Scholarship or Job Offer Detection/code"
```

### 3. Create a Virtual Environment

**Windows:**

```bash
python -m venv .venv
.venv\Scripts\activate
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 4. Install Dependencies

```bash
pip install -r requirements-dev.txt
```

### 5. Configure the Application

Set a secure secret key before running in production.

For local development, the application has a development-only fallback secret. For production, configure:

```text
APP_ENV=production
SECRET_KEY=your-secure-random-secret
```

Do not commit real secrets to GitHub.

### 6. Run the Application

```bash
flask --app wsgi run
```

Open your browser:

```text
http://127.0.0.1:5000
```

---

## 🧪 Running Tests

Run the automated test suite from the `code/` directory:

```bash
pytest
```

The test suite covers:

- Scam detection rules
- Text normalisation
- Tamil and Tanglish patterns
- Risk-scoring logic
- Web page functionality
- API validation
- CSRF protection
- HTML injection prevention
- Browser-specific history privacy
- Missing-model fallback

---

## 📡 JSON API

The application provides a REST-style JSON endpoint.

### Predict Endpoint

```http
POST /api/v1/predict
Content-Type: application/json
```

Example request:

```json
{
  "text": "Congratulations! You have been selected for a job. Pay Rs 1500 registration fee through UPI to confirm your joining."
}
```

Example response structure:

```json
{
  "verdict": "high",
  "verdict_label": "High risk - likely a scam",
  "risk_score": 0.85,
  "risk_percent": 85,
  "offer_type": "Job / internship offer",
  "red_flags": [],
  "ml": {
    "available": true,
    "probability": 0.92
  },
  "model": {
    "available": true
  },
  "disclaimer": "Decision-support only. Always verify offers on the organisation's official website."
}
```

The exact score and detected warning signs depend on the submitted message.

### Other Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Main application |
| GET | `/about` | Detection methodology |
| GET | `/history` | Saved analysis history |
| GET | `/healthz` | Application health |
| GET | `/api/v1/status` | API and model status |
| POST | `/api/v1/predict` | Analyse a message |

An optional `API_KEY` environment variable enables API-key authentication through the `X-API-Key` request header.

---

## 📊 Model Evaluation

The existing project documentation reports the following evaluation results:

| Evaluation | Reported Result |
|---|---|
| EMSCAD dataset | 15,749 de-duplicated postings |
| Fraudulent postings | 708 |
| Cross-validation | 5-fold stratified validation |
| Logistic Regression F1 | Approximately 0.84 |
| Logistic Regression ROC-AUC | Approximately 0.986 |
| Short-message seed set | 89 manually written messages |
| Hand-written holdout | 30 messages |
| Holdout classification | 28 / 30 correct |

**Important:** These are development evaluation results, not guaranteed real-world accuracy. The hand-written holdout was created by the developer, and the main EMSCAD dataset consists primarily of older English job advertisements. Real-world performance, particularly for Tamil and Tanglish messages, may be lower.

For fresh evaluation, use:

```bash
python -m app.ml.evaluate --set holdout
```

---

## 🔐 Security & Privacy

The application includes several protective measures:

- CSRF protection for web forms.
- HTML escaping to reduce cross-site scripting risks.
- Security response headers.
- Maximum request-body size of 64 KB.
- Maximum analysed message length of 10,000 characters.
- Browser-specific ownership for saved analysis history.
- Automatic deletion of saved analyses after 30 days.
- Optional API-key authentication.

The application does not call an external generative-AI service for message analysis.

There is no user login system. Public API deployments should use API authentication and an appropriate rate limiter.

---

## ⚠️ Important Disclaimer

This application is designed as a fraud-awareness and decision-support tool.

A **High Risk** result indicates potentially fraudulent characteristics. A **Low Risk** result does not guarantee that a job offer or scholarship is genuine.

Always independently verify the organisation, recruiter, scholarship provider, and application portal before paying money or sharing sensitive information.

Never share OTPs, passwords, banking credentials, or confidential personal information with unverified contacts.

---

## 🔮 Future Improvements

- Expand Tamil and Tanglish training data.
- Improve model validation and calibration.
- Move feature extraction inside the model-training cross-validation pipeline.
- Add rate limiting to the API.
- Improve phishing URL analysis.
- Add more real-world anonymised scam examples.
- Expand evaluation using independent, unseen datasets.
- Improve deployment and persistent database support.

---

## 👨‍💻 Author

**Fake Scholarship & Job Offer Detection System**

Built using Python, Flask, Machine Learning, and explainable fraud-detection techniques.

---

⭐ If you find this project useful, consider giving the repository a star!
