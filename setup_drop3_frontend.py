# One-command generator for the HireGuard Drop 3 Web Frontend & Flask static integration.

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent

BACKEND_APP_PY = '''# Flask application factory for HireGuard Drop 2 + Drop 3 Web UI.

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, send_from_directory
from sqlalchemy import text

from backend.config import Config
from backend.extensions import cors, db, jwt
from backend.ml_service import HireGuardMLService
from backend.routes.admin import admin_bp
from backend.routes.analysis import analysis_bp
from backend.routes.auth import auth_bp

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(config_object: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    app.extensions["ml_service"] = HireGuardMLService(app.config["MODEL_DIR"])

    app.register_blueprint(auth_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(admin_bp)

    @app.get("/api/health")
    def health_check():
        db_ok = True
        db_dialect = db.engine.dialect.name
        try:
            db.session.execute(text("SELECT 1"))
        except Exception:
            db_ok = False

        ml_svc: HireGuardMLService = app.extensions["ml_service"]
        return jsonify(
            {
                "status": "healthy" if (db_ok and ml_svc.nfr12_verified) else "degraded",
                "database": {"connected": db_ok, "dialect": db_dialect},
                "model": {
                    "version": ml_svc.model_version,
                    "explainer": ml_svc.explainer_backend,
                    "nfr12_verified": ml_svc.nfr12_verified,
                },
            }
        ), 200

    @app.get("/")
    def serve_index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/<path:filename>")
    def serve_frontend_assets(filename: str):
        if filename.startswith("api/"):
            return jsonify({"error": "Not found"}), 404
        asset = FRONTEND_DIR / filename
        if asset.is_file():
            return send_from_directory(FRONTEND_DIR, filename)
        return send_from_directory(FRONTEND_DIR, "index.html")

    with app.app_context():
        db.create_all()

    return app
'''

INDEX_HTML = '''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>HireGuard | AI-Powered Job Fraud Detection</title>
  <link rel="stylesheet" href="/styles.css" />
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <div class="brand-logo" aria-hidden="true">HG</div>
      <div>
        <h1>HireGuard</h1>
        <p class="subtitle">Stylometric Recruitment Fraud Detection &amp; XAI Portal</p>
      </div>
    </div>

    <div class="topbar-right">
      <div id="healthBadge" class="health-pill health-loading" title="Backend &amp; Model Status">
        <span class="dot"></span>
        <span id="healthText">Checking API...</span>
      </div>

      <div id="authArea" class="auth-area">
        <button id="openAuthBtn" class="btn btn-outline" type="button">Sign In / Register</button>
      </div>
    </div>
  </header>

  <nav class="nav-tabs" aria-label="Primary views">
    <button class="tab-btn active" data-tab="scanner" type="button">Job Scam Scanner</button>
    <button class="tab-btn" data-tab="history" type="button">My Scan History</button>
    <button id="adminTabBtn" class="tab-btn hidden" data-tab="admin" type="button">Admin &amp; Benchmarks</button>
  </nav>

  <main class="container">
    <!-- TAB 1: JOB SCAM SCANNER -->
    <section id="tab-scanner" class="tab-panel active">
      <div class="grid-two">
        <!-- Input Form Card -->
        <div class="card">
          <div class="card-header">
            <div>
              <h2>Analyze Job Posting</h2>
              <p class="muted">Paste a job listing from WhatsApp, BrighterMonday, LinkedIn, or email for real-time Random Forest + SHAP screening.</p>
            </div>
            <div class="preset-group">
              <button id="loadScamPreset" class="btn btn-chip btn-chip-danger" type="button">Sample Scam</button>
              <button id="loadLegitPreset" class="btn btn-chip btn-chip-safe" type="button">Sample Legit</button>
            </div>
          </div>

          <form id="analyzeForm" class="form-stack">
            <div class="form-row">
              <div class="form-group">
                <label for="jobTitle">Job Title *</label>
                <input id="jobTitle" name="title" type="text" placeholder="e.g., Data Entry Clerk or Backend Software Engineer" required />
              </div>
              <div class="form-group">
                <label for="sourcePlatform">Source Platform</label>
                <select id="sourcePlatform" name="source_platform">
                  <option value="Manual Paste">Manual Paste</option>
                  <option value="WhatsApp / Telegram">WhatsApp / Telegram Forward</option>
                  <option value="BrighterMonday Kenya">BrighterMonday Kenya</option>
                  <option value="Fuzu">Fuzu</option>
                  <option value="MyJobMag">MyJobMag</option>
                  <option value="LinkedIn">LinkedIn</option>
                  <option value="Email / SMS">Direct Email / SMS</option>
                </select>
              </div>
            </div>

            <div class="form-group">
              <label for="companyProfile">Company Name / Profile</label>
              <input id="companyProfile" name="company_profile" type="text" placeholder="e.g., Safaricom PLC or leave blank if undisclosed" />
            </div>

            <div class="form-group">
              <label for="jobDescription">Job Description &amp; Contact Instructions *</label>
              <textarea id="jobDescription" name="description" rows="6" placeholder="Paste the full job advert text, salary claims, application fees, email addresses, or phone contacts..." required></textarea>
            </div>

            <div class="form-row">
              <div class="form-group">
                <label for="jobRequirements">Requirements (Optional)</label>
                <textarea id="jobRequirements" name="requirements" rows="3" placeholder="Qualifications, years of experience, skills..."></textarea>
              </div>
              <div class="form-group">
                <label for="jobBenefits">Benefits &amp; Compensation (Optional)</label>
                <textarea id="jobBenefits" name="benefits" rows="3" placeholder="Salary range, medical cover, allowances..."></textarea>
              </div>
            </div>

            <div class="form-actions">
              <button id="clearFormBtn" class="btn btn-ghost" type="button">Clear</button>
              <button id="analyzeSubmitBtn" class="btn btn-primary" type="submit">Run Fraud Analysis</button>
            </div>
            <p class="privacy-note">Privacy (NFR-09): Emails and phone numbers are automatically redacted before database storage.</p>
          </form>
        </div>

        <!-- Results & Explainability Card -->
        <div class="card" id="resultCard">
          <div id="resultEmpty" class="empty-state">
            <div class="empty-icon">SHAP</div>
            <h3>Awaiting Job Posting</h3>
            <p class="muted">Submit a posting on the left—or click <strong>Sample Scam</strong> / <strong>Sample Legit</strong>—to inspect tree-vote probability scores and feature-level SHAP attributions.</p>
          </div>

          <div id="resultContent" class="hidden">
            <div class="verdict-banner" id="verdictBanner">
              <div>
                <span class="badge" id="riskBandBadge">HIGH RISK</span>
                <h2 id="verdictHeading">Fraudulent</h2>
                <p id="verdictSubtext" class="muted">Model probability exceeds the 0.50 decision threshold.</p>
              </div>
              <div class="score-box">
                <span class="score-value" id="fraudScorePct">84.8%</span>
                <span class="score-label">Fraud Probability</span>
              </div>
            </div>

            <div class="meter-track" aria-hidden="true">
              <div id="meterFill" class="meter-fill" style="width: 0%"></div>
              <div id="meterThreshold" class="meter-threshold" style="left: 50%" title="Decision Threshold (50%)"></div>
            </div>

            <div class="meta-strip">
              <span><strong>Record ID:</strong> #<span id="resAnalysisId">-</span></span>
              <span><strong>Explainer:</strong> <span id="resExplainer">-</span></span>
              <span><strong>Latency:</strong> <span id="resLatency">-</span> ms</span>
            </div>

            <div class="section-block">
              <h3>Top Stylometric Risk Drivers (SHAP Attribution)</h3>
              <p class="muted small">Positive values (red) push the prediction toward Fraudulent; negative values (green) indicate legitimate writing patterns.</p>
              <div id="shapBars" class="shap-list"></div>
            </div>

            <details class="section-block vector-details">
              <summary>Inspect All 12 Stylometric Features</summary>
              <div class="table-wrap">
                <table class="data-table compact">
                  <thead>
                    <tr>
                      <th>Feature Key</th>
                      <th>Extracted Value</th>
                    </tr>
                  </thead>
                  <tbody id="featureVectorBody"></tbody>
                </table>
              </div>
            </details>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 2: USER SCAN HISTORY -->
    <section id="tab-history" class="tab-panel">
      <div class="card">
        <div class="card-header">
          <div>
            <h2>My Scan History</h2>
            <p class="muted">Review past job scans stored in PostgreSQL and flag false positives/negatives to improve future model retraining.</p>
          </div>
          <button id="refreshHistoryBtn" class="btn btn-outline" type="button">Refresh</button>
        </div>

        <div id="historyGuestPrompt" class="empty-state">
          <h3>Sign In Required</h3>
          <p class="muted">Sign in or create an account to save and review your personal scan history.</p>
          <button id="historyLoginBtn" class="btn btn-primary" type="button">Sign In / Register</button>
        </div>

        <div id="historyTableWrap" class="table-wrap hidden">
          <table class="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Job Title</th>
                <th>Platform</th>
                <th>Score</th>
                <th>Verdict</th>
                <th>Date</th>
                <th>Accuracy Feedback</th>
              </tr>
            </thead>
            <tbody id="historyBody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 3: ADMIN & BENCHMARKS -->
    <section id="tab-admin" class="tab-panel">
      <div class="kpi-grid" id="adminKpis">
        <div class="kpi-card">
          <span class="kpi-label">Total Scans</span>
          <strong class="kpi-val" id="kpiTotalScans">0</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Flagged Fraudulent</span>
          <strong class="kpi-val danger-text" id="kpiFraudScans">0</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Verified Legitimate</span>
          <strong class="kpi-val safe-text" id="kpiLegitScans">0</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Fraud Flag Rate</span>
          <strong class="kpi-val" id="kpiFlagRate">0%</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Registered Users</span>
          <strong class="kpi-val" id="kpiTotalUsers">0</strong>
        </div>
      </div>

      <div class="grid-two">
        <div class="card">
          <div class="card-header">
            <div>
              <h2>NFR-08 Model Benchmarks (Held-Out Test Set)</h2>
              <p class="muted">Comparative evaluation of the 12-feature Random Forest against baselines.</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>ROC-AUC</th>
                  <th>PR-AUC</th>
                  <th>F1-Score</th>
                  <th>Precision</th>
                  <th>Recall</th>
                </tr>
              </thead>
              <tbody id="overallBenchBody"></tbody>
            </table>
          </div>

          <h3 class="mt-lg">Regional Subset Performance (Kenya vs. EMSCAD)</h3>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Subset / Model</th>
                  <th>Samples</th>
                  <th>ROC-AUC</th>
                  <th>F1-Score</th>
                  <th>Precision</th>
                  <th>Recall</th>
                </tr>
              </thead>
              <tbody id="subsetBenchBody"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h2>Recent Flagged Postings</h2>
              <p class="muted">Latest postings classified as Fraudulent across all users.</p>
            </div>
            <button id="refreshAdminBtn" class="btn btn-outline" type="button">Refresh</button>
          </div>
          <div id="recentFlaggedList" class="flagged-list"></div>
        </div>
      </div>

      <div class="grid-two mt-lg">
        <div class="card">
          <h2>User Accounts &amp; Role Management</h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Username</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody id="adminUsersBody"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h2>System Audit Logs</h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Target</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody id="auditLogsBody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  </main>

  <!-- AUTH MODAL -->
  <div id="authModal" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="authModalTitle">
    <div class="modal-card">
      <div class="modal-header">
        <h2 id="authModalTitle">Sign In to HireGuard</h2>
        <button id="closeAuthModal" class="btn-icon" type="button" aria-label="Close">&times;</button>
      </div>

      <div class="auth-switch">
        <button id="modeLoginBtn" class="switch-btn active" type="button">Sign In</button>
        <button id="modeRegisterBtn" class="switch-btn" type="button">Create Account</button>
      </div>

      <form id="authForm" class="form-stack">
        <div id="usernameGroup" class="form-group hidden">
          <label for="authUsername">Username</label>
          <input id="authUsername" type="text" placeholder="e.g., mel_researcher" />
        </div>
        <div class="form-group">
          <label for="authEmail">Email Address</label>
          <input id="authEmail" type="email" placeholder="mel@strathmore.edu" required />
        </div>
        <div class="form-group">
          <label for="authPassword">Password (min 8 characters)</label>
          <input id="authPassword" type="password" placeholder="••••••••" required />
        </div>
        <div id="authError" class="error-box hidden"></div>
        <button id="authSubmitBtn" class="btn btn-primary full-width" type="submit">Sign In</button>
      </form>
    </div>
  </div>

  <div id="toast" class="toast hidden" role="status"></div>

  <script src="/app.js"></script>
</body>
</html>
'''

STYLES_CSS = '''/* HireGuard Drop 3 Stylesheet */
:root {
  --bg: #f4f6f9;
  --surface: #ffffff;
  --border: #dfe4ec;
  --text: #162032;
  --muted: #5a677d;
  --primary: #1d4ed8;
  --primary-hover: #1e40af;
  --danger: #dc2626;
  --danger-bg: #fef2f2;
  --danger-border: #fecaca;
  --warn: #d97706;
  --warn-bg: #fffbeb;
  --safe: #059669;
  --safe-bg: #ecfdf5;
  --safe-border: #a7f3d0;
  --radius: 10px;
  --shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
}

* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.5;
}

.topbar {
  background: #0f172a;
  color: #f8fafc;
  padding: 0.9rem 2rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 1rem;
}
.brand { display: flex; align-items: center; gap: 0.85rem; }
.brand-logo {
  width: 40px; height: 40px; border-radius: 8px;
  background: linear-gradient(135deg, #2563eb, #10b981);
  display: grid; place-items: center;
  font-weight: 800; font-size: 1rem; color: #fff;
}
.brand h1 { margin: 0; font-size: 1.2rem; letter-spacing: 0.2px; }
.subtitle { margin: 0; font-size: 0.78rem; color: #94a3b8; }

.topbar-right { display: flex; align-items: center; gap: 1rem; flex-wrap: wrap; }
.health-pill {
  display: inline-flex; align-items: center; gap: 0.45rem;
  padding: 0.35rem 0.75rem; border-radius: 999px;
  font-size: 0.78rem; font-weight: 600;
  background: rgba(255,255,255,0.08); color: #e2e8f0;
}
.health-pill .dot { width: 8px; height: 8px; border-radius: 50%; background: #94a3b8; }
.health-pill.healthy .dot { background: #10b981; }
.health-pill.degraded .dot { background: #ef4444; }

.auth-area { display: flex; align-items: center; gap: 0.65rem; font-size: 0.85rem; }
.user-chip {
  background: rgba(255,255,255,0.12); padding: 0.35rem 0.75rem;
  border-radius: 999px; font-weight: 600;
}

.nav-tabs {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 0 2rem;
  display: flex;
  gap: 0.5rem;
}
.tab-btn {
  background: none; border: none; border-bottom: 3px solid transparent;
  padding: 0.85rem 1.1rem; font-size: 0.92rem; font-weight: 600;
  color: var(--muted); cursor: pointer;
}
.tab-btn:hover { color: var(--text); }
.tab-btn.active { color: var(--primary); border-bottom-color: var(--primary); }

.container { max-width: 1320px; margin: 1.5rem auto; padding: 0 1.5rem 3rem; }
.tab-panel { display: none; }
.tab-panel.active { display: block; }

.grid-two { display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 1.5rem; align-items: start; }
@media (max-width: 960px) { .grid-two { grid-template-columns: 1fr; } }

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 1.4rem;
  box-shadow: var(--shadow);
}
.card-header {
  display: flex; justify-content: space-between; align-items: flex-start;
  gap: 1rem; margin-bottom: 1rem; flex-wrap: wrap;
}
.card h2 { margin: 0 0 0.25rem; font-size: 1.15rem; }
.card h3 { margin: 0 0 0.4rem; font-size: 0.98rem; }
.muted { color: var(--muted); margin: 0; font-size: 0.88rem; }
.small { font-size: 0.8rem; }
.mt-lg { margin-top: 1.4rem; }

.form-stack { display: flex; flex-direction: column; gap: 0.9rem; }
.form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.9rem; }
@media (max-width: 600px) { .form-row { grid-template-columns: 1fr; } }
.form-group { display: flex; flex-direction: column; gap: 0.3rem; }
label { font-size: 0.82rem; font-weight: 600; color: var(--text); }
input, select, textarea {
  width: 100%; padding: 0.58rem 0.72rem;
  border: 1px solid var(--border); border-radius: 7px;
  font: inherit; font-size: 0.9rem; background: #fff; color: var(--text);
}
input:focus, select:focus, textarea:focus {
  outline: none; border-color: var(--primary);
  box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.12);
}
.form-actions { display: flex; justify-content: flex-end; gap: 0.65rem; }
.privacy-note { font-size: 0.78rem; color: var(--muted); margin: 0; }

.btn {
  border: none; border-radius: 7px; padding: 0.55rem 1rem;
  font: inherit; font-size: 0.88rem; font-weight: 600; cursor: pointer;
}
.btn:disabled { opacity: 0.6; cursor: not-allowed; }
.btn-primary { background: var(--primary); color: #fff; }
.btn-primary:hover { background: var(--primary-hover); }
.btn-outline { background: transparent; border: 1px solid rgba(255,255,255,0.35); color: #fff; }
.card .btn-outline { border-color: var(--border); color: var(--text); }
.btn-ghost { background: #eef2f6; color: var(--text); }
.full-width { width: 100%; }

.preset-group { display: flex; gap: 0.45rem; }
.btn-chip { padding: 0.32rem 0.65rem; font-size: 0.78rem; border-radius: 6px; }
.btn-chip-danger { background: var(--danger-bg); color: var(--danger); border: 1px solid var(--danger-border); }
.btn-chip-safe { background: var(--safe-bg); color: var(--safe); border: 1px solid var(--safe-border); }

.empty-state { text-align: center; padding: 3rem 1.5rem; }
.empty-icon {
  display: inline-block; padding: 0.5rem 0.9rem; border-radius: 8px;
  background: #eff6ff; color: var(--primary); font-weight: 800; margin-bottom: 0.6rem;
}

.verdict-banner {
  display: flex; justify-content: space-between; align-items: center;
  padding: 1rem 1.15rem; border-radius: 9px; gap: 1rem;
  border: 1px solid var(--border);
}
.verdict-banner.fraud { background: var(--danger-bg); border-color: var(--danger-border); }
.verdict-banner.legit { background: var(--safe-bg); border-color: var(--safe-border); }
.badge {
  display: inline-block; font-size: 0.72rem; font-weight: 700;
  padding: 0.18rem 0.55rem; border-radius: 999px; letter-spacing: 0.4px;
  text-transform: uppercase; margin-bottom: 0.25rem;
}
.fraud .badge { background: var(--danger); color: #fff; }
.legit .badge { background: var(--safe); color: #fff; }

.score-box { text-align: right; }
.score-value { display: block; font-size: 1.85rem; font-weight: 800; line-height: 1.1; }
.fraud .score-value { color: var(--danger); }
.legit .score-value { color: var(--safe); }
.score-label { font-size: 0.75rem; color: var(--muted); font-weight: 600; }

.meter-track {
  position: relative; height: 10px; background: #e2e8f0;
  border-radius: 999px; margin: 0.9rem 0; overflow: visible;
}
.meter-fill { height: 100%; border-radius: 999px; transition: width 0.35s ease; }
.meter-threshold {
  position: absolute; top: -4px; width: 2px; height: 18px;
  background: #0f172a;
}

.meta-strip {
  display: flex; flex-wrap: wrap; gap: 1rem; font-size: 0.8rem;
  color: var(--muted); padding-bottom: 0.9rem; border-bottom: 1px solid var(--border);
}

.section-block { margin-top: 1.1rem; }
.shap-list { display: flex; flex-direction: column; gap: 0.65rem; margin-top: 0.65rem; }
.shap-item {
  border: 1px solid var(--border); border-radius: 7px; padding: 0.55rem 0.75rem;
  background: #fafbfd;
}
.shap-top { display: flex; justify-content: space-between; font-size: 0.84rem; font-weight: 600; }
.shap-sub { display: flex; justify-content: space-between; font-size: 0.76rem; color: var(--muted); margin: 0.15rem 0 0.35rem; }
.shap-bar-bg { height: 7px; background: #e5e7eb; border-radius: 999px; overflow: hidden; }
.shap-bar-fill { height: 100%; border-radius: 999px; }
.impact-pos { color: var(--danger); }
.impact-neg { color: var(--safe); }
.fill-pos { background: var(--danger); }
.fill-neg { background: var(--safe); }

.vector-details summary { cursor: pointer; font-weight: 600; font-size: 0.88rem; color: var(--primary); }

.table-wrap { overflow-x: auto; margin-top: 0.5rem; }
.data-table { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
.data-table th, .data-table td {
  text-align: left; padding: 0.55rem 0.65rem; border-bottom: 1px solid var(--border);
}
.data-table th { background: #f8fafc; font-weight: 700; color: var(--muted); font-size: 0.78rem; text-transform: uppercase; }
.data-table.compact td, .data-table.compact th { padding: 0.38rem 0.55rem; }

.pill {
  display: inline-block; padding: 0.15rem 0.5rem; border-radius: 999px;
  font-size: 0.75rem; font-weight: 700;
}
.pill-fraud { background: var(--danger-bg); color: var(--danger); }
.pill-legit { background: var(--safe-bg); color: var(--safe); }

.fb-group { display: flex; gap: 0.3rem; flex-wrap: wrap; }
.fb-btn {
  padding: 0.22rem 0.48rem; font-size: 0.73rem; border-radius: 5px;
  border: 1px solid var(--border); background: #fff; cursor: pointer;
}
.fb-btn.selected { background: var(--primary); color: #fff; border-color: var(--primary); }

.kpi-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 1rem; margin-bottom: 1.4rem;
}
.kpi-card {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 1rem 1.15rem; box-shadow: var(--shadow);
}
.kpi-label { display: block; font-size: 0.78rem; font-weight: 600; color: var(--muted); }
.kpi-val { display: block; font-size: 1.65rem; font-weight: 800; margin-top: 0.2rem; }
.danger-text { color: var(--danger); }
.safe-text { color: var(--safe); }

.flagged-list { display: flex; flex-direction: column; gap: 0.65rem; }
.flagged-item {
  border: 1px solid var(--danger-border); background: var(--danger-bg);
  border-radius: 8px; padding: 0.65rem 0.85rem;
}
.flagged-item-head { display: flex; justify-content: space-between; font-weight: 700; font-size: 0.88rem; }

.modal-backdrop {
  position: fixed; inset: 0; background: rgba(15, 23, 42, 0.55);
  display: grid; place-items: center; padding: 1rem; z-index: 50;
}
.modal-card {
  background: #fff; border-radius: var(--radius); width: 100%; max-width: 410px;
  padding: 1.4rem; box-shadow: 0 12px 30px rgba(0,0,0,0.2);
}
.modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.85rem; }
.modal-header h2 { margin: 0; font-size: 1.1rem; }
.btn-icon { background: none; border: none; font-size: 1.5rem; cursor: pointer; color: var(--muted); }
.auth-switch { display: grid; grid-template-columns: 1fr 1fr; gap: 0.4rem; margin-bottom: 1rem; background: #f1f5f9; padding: 0.25rem; border-radius: 8px; }
.switch-btn { border: none; background: transparent; padding: 0.45rem; border-radius: 6px; font-weight: 600; cursor: pointer; }
.switch-btn.active { background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
.error-box { background: var(--danger-bg); color: var(--danger); border: 1px solid var(--danger-border); padding: 0.5rem 0.7rem; border-radius: 6px; font-size: 0.82rem; }

.toast {
  position: fixed; bottom: 1.25rem; right: 1.25rem;
  background: #0f172a; color: #fff; padding: 0.65rem 1rem;
  border-radius: 8px; font-size: 0.85rem; box-shadow: 0 6px 18px rgba(0,0,0,0.2); z-index: 60;
}
.hidden { display: none !important; }
'''

APP_JS = '''// HireGuard Drop 3 Frontend Controller

const API_BASE = "/api";

const state = {
  token: localStorage.getItem("hg_token") || null,
  user: JSON.parse(localStorage.getItem("hg_user") || "null"),
  authMode: "login",
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function apiFetch(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

// 1. Health Check
async function refreshHealth() {
  const badge = document.getElementById("healthBadge");
  const text = document.getElementById("healthText");
  try {
    const h = await apiFetch("/health");
    badge.className = `health-pill ${h.status === "healthy" ? "healthy" : "degraded"}`;
    text.textContent = `${h.status.toUpperCase()} | DB: ${h.database.dialect} | ${h.model.explainer}`;
  } catch (err) {
    badge.className = "health-pill degraded";
    text.textContent = "API Offline";
  }
}

// 2. Auth UI & Session Management
function updateAuthUI() {
  const authArea = document.getElementById("authArea");
  const adminTab = document.getElementById("adminTabBtn");
  const historyPrompt = document.getElementById("historyGuestPrompt");
  const historyWrap = document.getElementById("historyTableWrap");

  if (state.user && state.token) {
    authArea.innerHTML = `
      <span class="user-chip">${esc(state.user.username)} (${esc(state.user.role)})</span>
      <button id="logoutBtn" class="btn btn-outline" type="button">Sign Out</button>
    `;
    document.getElementById("logoutBtn").addEventListener("click", logout);

    if (state.user.role === "admin") {
      adminTab.classList.remove("hidden");
    } else {
      adminTab.classList.add("hidden");
    }
    historyPrompt.classList.add("hidden");
    historyWrap.classList.remove("hidden");
  } else {
    authArea.innerHTML = `<button id="openAuthBtn" class="btn btn-outline" type="button">Sign In / Register</button>`;
    document.getElementById("openAuthBtn").addEventListener("click", () => openAuthModal("login"));
    adminTab.classList.add("hidden");
    historyPrompt.classList.remove("hidden");
    historyWrap.classList.add("hidden");
  }
}

function logout() {
  state.token = null;
  state.user = null;
  localStorage.removeItem("hg_token");
  localStorage.removeItem("hg_user");
  updateAuthUI();
  switchTab("scanner");
  showToast("Signed out.");
}

function openAuthModal(mode = "login") {
  state.authMode = mode;
  const modal = document.getElementById("authModal");
  const title = document.getElementById("authModalTitle");
  const userGroup = document.getElementById("usernameGroup");
  const submitBtn = document.getElementById("authSubmitBtn");
  const errBox = document.getElementById("authError");

  errBox.classList.add("hidden");
  document.getElementById("modeLoginBtn").classList.toggle("active", mode === "login");
  document.getElementById("modeRegisterBtn").classList.toggle("active", mode === "register");

  if (mode === "register") {
    title.textContent = "Create HireGuard Account";
    userGroup.classList.remove("hidden");
    submitBtn.textContent = "Register";
  } else {
    title.textContent = "Sign In to HireGuard";
    userGroup.classList.add("hidden");
    submitBtn.textContent = "Sign In";
  }
  modal.classList.remove("hidden");
}

function closeAuthModal() {
  document.getElementById("authModal").classList.add("hidden");
}

async function handleAuthSubmit(e) {
  e.preventDefault();
  const errBox = document.getElementById("authError");
  errBox.classList.add("hidden");

  const email = document.getElementById("authEmail").value.trim();
  const password = document.getElementById("authPassword").value;
  const username = document.getElementById("authUsername").value.trim();

  try {
    const endpoint = state.authMode === "register" ? "/auth/register" : "/auth/login";
    const payload = state.authMode === "register" ? { username, email, password } : { email, password };
    const res = await apiFetch(endpoint, { method: "POST", body: JSON.stringify(payload) });

    state.token = res.access_token;
    state.user = res.user;
    localStorage.setItem("hg_token", state.token);
    localStorage.setItem("hg_user", JSON.stringify(state.user));

    closeAuthModal();
    updateAuthUI();
    showToast(`Welcome, ${state.user.username}!`);
    if (document.getElementById("tab-history").classList.contains("active")) loadHistory();
    if (state.user.role === "admin" && document.getElementById("tab-admin").classList.contains("active")) loadAdminDashboard();
  } catch (err) {
    errBox.textContent = err.message;
    errBox.classList.remove("hidden");
  }
}

// 3. Tab Navigation
function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });

  if (tabName === "history" && state.token) loadHistory();
  if (tabName === "admin" && state.user?.role === "admin") loadAdminDashboard();
}

// 4. Job Scam Analyzer
function renderAnalysisResult(res) {
  document.getElementById("resultEmpty").classList.add("hidden");
  document.getElementById("resultContent").classList.remove("hidden");

  const isFraud = res.verdict === "Fraudulent";
  const banner = document.getElementById("verdictBanner");
  banner.className = `verdict-banner ${isFraud ? "fraud" : "legit"}`;

  const pct = (res.fraud_score * 100).toFixed(1);
  const threshPct = (res.decision_threshold * 100).toFixed(0);

  document.getElementById("riskBandBadge").textContent = `${res.risk_band} Risk`;
  document.getElementById("verdictHeading").textContent = res.verdict;
  document.getElementById("verdictSubtext").textContent = isFraud
    ? `Tree-vote score (${pct}%) exceeds the ${threshPct}% threshold. Exercise extreme caution.`
    : `Tree-vote score (${pct}%) is below the ${threshPct}% fraud threshold.`;
  document.getElementById("fraudScorePct").textContent = `${pct}%`;

  const fill = document.getElementById("meterFill");
  fill.style.width = `${Math.min(100, Math.max(2, res.fraud_score * 100))}%`;
  fill.style.background = isFraud ? "#dc2626" : "#059669";
  document.getElementById("meterThreshold").style.left = `${threshPct}%`;

  document.getElementById("resAnalysisId").textContent = res.analysis_id;
  document.getElementById("resExplainer").textContent = res.explainer_backend;
  document.getElementById("resLatency").textContent = res.inference_ms;

  // SHAP Bars
  const shapContainer = document.getElementById("shapBars");
  const indicators = res.top_indicators || [];
  const maxAbs = Math.max(0.01, ...indicators.map((i) => Math.abs(i.impact)));

  shapContainer.innerHTML = indicators
    .map((item) => {
      const pos = item.impact >= 0;
      const widthPct = Math.min(100, (Math.abs(item.impact) / maxAbs) * 100).toFixed(1);
      const sign = pos ? "+" : "";
      return `
        <div class="shap-item">
          <div class="shap-top">
            <span>${esc(item.label)}</span>
            <span class="${pos ? "impact-pos" : "impact-neg"}">${sign}${item.impact.toFixed(4)}</span>
          </div>
          <div class="shap-sub">
            <span>Feature: <code>${esc(item.feature)}</code></span>
            <span>Observed value: <strong>${item.value}</strong></span>
          </div>
          <div class="shap-bar-bg">
            <div class="shap-bar-fill ${pos ? "fill-pos" : "fill-neg"}" style="width: ${widthPct}%"></div>
          </div>
        </div>
      `;
    })
    .join("");

  // Full 12-feature vector table
  const vecBody = document.getElementById("featureVectorBody");
  vecBody.innerHTML = Object.entries(res.feature_vector || {})
    .map(([k, v]) => `<tr><td><code>${esc(k)}</code></td><td>${v}</td></tr>`)
    .join("");
}

async function handleAnalyzeSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById("analyzeSubmitBtn");
  btn.disabled = true;
  btn.textContent = "Analyzing...";

  const payload = {
    title: document.getElementById("jobTitle").value.trim(),
    source_platform: document.getElementById("sourcePlatform").value,
    company_profile: document.getElementById("companyProfile").value.trim(),
    description: document.getElementById("jobDescription").value.trim(),
    requirements: document.getElementById("jobRequirements").value.trim(),
    benefits: document.getElementById("jobBenefits").value.trim(),
  };

  try {
    const res = await apiFetch("/analyze", { method: "POST", body: JSON.stringify(payload) });
    renderAnalysisResult(res);
    showToast(`Analysis complete (#${res.analysis_id}: ${res.verdict})`);
  } catch (err) {
    showToast(`Error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Fraud Analysis";
  }
}

// 5. Scan History & Feedback
async function loadHistory() {
  if (!state.token) return;
  const tbody = document.getElementById("historyBody");
  tbody.innerHTML = `<tr><td colspan="7" class="muted">Loading scan history...</td></tr>`;

  try {
    const data = await apiFetch("/history?per_page=25");
    if (!data.items.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted">No scans recorded yet. Analyze a posting to populate your history.</td></tr>`;
      return;
    }

    tbody.innerHTML = data.items
      .map((row) => {
        const isFraud = row.verdict === "Fraudulent";
        const fb = row.user_feedback || "";
        return `
          <tr>
            <td>#${row.id}</td>
            <td><strong>${esc(row.title)}</strong></td>
            <td>${esc(row.source_platform || "-")}</td>
            <td>${(row.fraud_score * 100).toFixed(1)}%</td>
            <td><span class="pill ${isFraud ? "pill-fraud" : "pill-legit"}">${esc(row.verdict)}</span></td>
            <td>${new Date(row.created_at).toLocaleString()}</td>
            <td>
              <div class="fb-group" data-id="${row.id}">
                <button class="fb-btn ${fb === "accurate" ? "selected" : ""}" data-fb="accurate" type="button">Accurate</button>
                <button class="fb-btn ${fb === "false_positive" ? "selected" : ""}" data-fb="false_positive" type="button">False Pos</button>
                <button class="fb-btn ${fb === "false_negative" ? "selected" : ""}" data-fb="false_negative" type="button">False Neg</button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".fb-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.parentElement.dataset.id;
        const feedback = btn.dataset.fb;
        try {
          await apiFetch(`/history/${id}/feedback`, {
            method: "POST",
            body: JSON.stringify({ feedback }),
          });
          showToast(`Saved feedback (${feedback}) for scan #${id}`);
          loadHistory();
        } catch (err) {
          showToast(err.message);
        }
      });
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" class="danger-text">${esc(err.message)}</td></tr>`;
  }
}

// 6. Admin Analytics & NFR-08 Benchmarks
async function loadAdminDashboard() {
  if (state.user?.role !== "admin") return;
  try {
    const [stats, usersRes, logsRes] = await Promise.all([
      apiFetch("/admin/stats"),
      apiFetch("/admin/users"),
      apiFetch("/admin/audit-logs?limit=15"),
    ]);

    const s = stats.summary;
    document.getElementById("kpiTotalScans").textContent = s.total_scans;
    document.getElementById("kpiFraudScans").textContent = s.fraudulent_scans;
    document.getElementById("kpiLegitScans").textContent = s.legitimate_scans;
    document.getElementById("kpiFlagRate").textContent = `${(s.flagged_rate * 100).toFixed(1)}%`;
    document.getElementById("kpiTotalUsers").textContent = s.total_users;

    // Overall NFR-08 table
    const bench = stats.model_info.benchmarks || {};
    document.getElementById("overallBenchBody").innerHTML = Object.entries(bench)
      .map(
        ([name, m]) => `
        <tr>
          <td><strong>${esc(name.replace(/_/g, " ").toUpperCase())}</strong></td>
          <td>${Number(m.roc_auc).toFixed(4)}</td>
          <td>${Number(m.pr_auc).toFixed(4)}</td>
          <td><strong>${Number(m.f1_score).toFixed(4)}</strong></td>
          <td>${Number(m.precision).toFixed(4)}</td>
          <td>${Number(m.recall).toFixed(4)}</td>
        </tr>`
      )
      .join("");

    // Subset NFR-08 table
    const subsets = stats.model_info.subset_benchmarks || {};
    const subsetRows = [];
    for (const [subName, models] of Object.entries(subsets)) {
      const rf = models.random_forest;
      if (rf) {
        subsetRows.push(`
          <tr>
            <td><strong>${esc(subName)} (RF)</strong></td>
            <td>${rf.n_samples}</td>
            <td>${Number(rf.roc_auc).toFixed(4)}</td>
            <td><strong>${Number(rf.f1_score).toFixed(4)}</strong></td>
            <td>${Number(rf.precision).toFixed(4)}</td>
            <td>${Number(rf.recall).toFixed(4)}</td>
          </tr>`);
      }
    }
    document.getElementById("subsetBenchBody").innerHTML = subsetRows.join("");

    // Recent flagged postings
    const flagged = stats.recent_flagged || [];
    document.getElementById("recentFlaggedList").innerHTML = flagged.length
      ? flagged
          .map(
            (r) => `
          <div class="flagged-item">
            <div class="flagged-item-head">
              <span>#${r.id} — ${esc(r.title)}</span>
              <span class="danger-text">${(r.fraud_score * 100).toFixed(1)}%</span>
            </div>
            <div class="muted small">Platform: ${esc(r.source_platform || "Manual")} | ${new Date(r.created_at).toLocaleString()}</div>
          </div>`
          )
          .join("")
      : `<p class="muted">No fraudulent postings flagged yet.</p>`;

    // Users table
    document.getElementById("adminUsersBody").innerHTML = (usersRes.users || [])
      .map(
        (u) => `
        <tr>
          <td>${u.id}</td>
          <td><strong>${esc(u.username)}</strong></td>
          <td>${esc(u.email)}</td>
          <td>${esc(u.role)}</td>
          <td>${u.is_active ? "Active" : "Disabled"}</td>
          <td>
            <button class="fb-btn toggle-role-btn" data-id="${u.id}" data-role="${u.role === "admin" ? "job_seeker" : "admin"}" type="button">
              Make ${u.role === "admin" ? "Job Seeker" : "Admin"}
            </button>
          </td>
        </tr>`
      )
      .join("");

    document.querySelectorAll(".toggle-role-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/admin/users/${btn.dataset.id}`, {
            method: "PATCH",
            body: JSON.stringify({ role: btn.dataset.role }),
          });
          showToast("Updated user role.");
          loadAdminDashboard();
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    // Audit logs
    document.getElementById("auditLogsBody").innerHTML = (logsRes.logs || [])
      .map(
        (l) => `
        <tr>
          <td>${new Date(l.created_at).toLocaleTimeString()}</td>
          <td>#${l.actor_user_id ?? "-"}</td>
          <td><code>${esc(l.action)}</code></td>
          <td>${esc(l.target_type || "")} #${esc(l.target_id || "")}</td>
          <td class="small">${esc(JSON.stringify(l.details || {}))}</td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(`Admin load failed: ${err.message}`);
  }
}

// Initialization
document.addEventListener("DOMContentLoaded", () => {
  refreshHealth();
  updateAuthUI();

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.getElementById("analyzeForm").addEventListener("submit", handleAnalyzeSubmit);
  document.getElementById("clearFormBtn").addEventListener("click", () => {
    document.getElementById("analyzeForm").reset();
  });

  document.getElementById("loadScamPreset").addEventListener("click", () => {
    document.getElementById("jobTitle").value = "URGENT: Online Data Entry Clerk (Nairobi) - Earn KES 4,500 Daily!";
    document.getElementById("sourcePlatform").value = "WhatsApp / Telegram";
    document.getElementById("companyProfile").value = "";
    document.getElementById("jobDescription").value =
      "Earn KES 4,500 daily working from your smartphone! No experience or CV needed. Pay a refundable KES 650 registration & portal activation fee via M-Pesa Till before onboarding. Limited slots available today! Contact fastonboarding.ke@gmail.com or WhatsApp +254 712 345 678 immediately.";
    document.getElementById("jobRequirements").value = "Must own a smartphone and M-Pesa line. Start immediately!";
    document.getElementById("jobBenefits").value = "Instant daily M-Pesa payouts, work from home, guaranteed income!";
  });

  document.getElementById("loadLegitPreset").addEventListener("click", () => {
    document.getElementById("jobTitle").value = "Junior Software Engineer - Backend Systems";
    document.getElementById("sourcePlatform").value = "BrighterMonday Kenya";
    document.getElementById("companyProfile").value =
      "Safaricom PLC is a leading communications and technology company in East Africa.";
    document.getElementById("jobDescription").value =
      "We are seeking a Junior Software Engineer to design, build, and maintain RESTful microservices, write automated unit and integration tests, and collaborate with cross-functional product engineering teams in Nairobi.";
    document.getElementById("jobRequirements").value =
      "Bachelor's degree in Computer Science or Software Engineering, 1+ year of experience with Python or Java, and familiarity with PostgreSQL and Git version control.";
    document.getElementById("jobBenefits").value =
      "Comprehensive medical cover, contributory pension scheme, annual leave, and structured engineering mentorship.";
  });

  document.getElementById("historyLoginBtn").addEventListener("click", () => openAuthModal("login"));
  document.getElementById("refreshHistoryBtn").addEventListener("click", loadHistory);
  document.getElementById("refreshAdminBtn").addEventListener("click", loadAdminDashboard);

  document.getElementById("closeAuthModal").addEventListener("click", closeAuthModal);
  document.getElementById("modeLoginBtn").addEventListener("click", () => openAuthModal("login"));
  document.getElementById("modeRegisterBtn").addEventListener("click", () => openAuthModal("register"));
  document.getElementById("authForm").addEventListener("submit", handleAuthSubmit);
});
'''


def main() -> None:
    app_target = ROOT / "backend" / "app.py"
    app_target.parent.mkdir(parents=True, exist_ok=True)
    app_target.write_text(BACKEND_APP_PY, encoding="utf-8")
    print("Updated backend/app.py to serve Drop 3 frontend at /")

    frontend_files = {
        "frontend/index.html": INDEX_HTML,
        "frontend/styles.css": STYLES_CSS,
        "frontend/app.js": APP_JS,
    }
    for rel_path, content in frontend_files.items():
        target = ROOT / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"Created {rel_path}")

    print("\nDrop 3 frontend package generated successfully!")


if __name__ == "__main__":
    main()
