# HireGuard — Explainable Recruitment Fraud Detection System

HireGuard detects fraudulent job postings using a 12-feature stylometric Random Forest classifier paired with SHAP TreeExplainer attributions, a Flask + SQLAlchemy REST API, and a React single-page interface.

## Project Structure
- `shared/` — Canonical 12-feature stylometric schema, text bounds (50–15,000 chars), and feature extractor.
- `ml/` — Reproducible training, baseline evaluation, free-email ablation, Google Colab notebook (`hireguard_colab.ipynb`), and serialized artifacts (`ml/artifacts/`).
- `backend/` — Flask REST API, JWT & Google OAuth authentication, PII sanitization, model version registry, and static SPA serving.
- `frontend/` — Modular React UI (Home, Job Scanner, Scan History, Admin Dashboard).

## Quick Local Run
```powershell
.\.venv\Scripts\python.exe -m backend.wsgi
```
Open `http://127.0.0.1:5000/`.
