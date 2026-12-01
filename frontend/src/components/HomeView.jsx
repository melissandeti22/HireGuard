import React from "react";

export default function HomeView({ user, onStartScan, onOpenAuth, onSelectPreset }) {
  return (
    <div className="tab-panel active">
      <section className="hero">
        <div className="hero-glow" aria-hidden="true" />
        <div className="hero-inner">
          <div className="hero-copy">
            <div className="eyebrow">
              <span className="eyebrow-dot" />
              Built for Kenyan Job Seekers
            </div>
            <h1>Verify Any Job Offer Before You Pay a Shilling or Share Your ID.</h1>
            <p className="hero-lead">
              Recruitment scams on WhatsApp, social media, and job boards rely on urgency, fake M-Pesa onboarding fees, and unverified Gmail contacts. HireGuard analyzes{" "}
              <strong>12 linguistic &amp; stylometric signals</strong> in milliseconds and explains exactly why a posting is safe or suspicious.
            </p>

            <div className="hero-cta-row">
              <button
                className="btn btn-primary btn-lg"
                onClick={onStartScan}
                type="button"
              >
                Scan a Job Posting Now <span aria-hidden="true">&rarr;</span>
              </button>
              <button
                className="btn btn-google-hero btn-lg"
                onClick={() => (user ? onStartScan() : onOpenAuth("login"))}
                type="button"
              >
                <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
                  <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
                  <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
                  <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
                  <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
                </svg>
                <span>{user ? `Signed in as ${user.username}` : "Sign In with Google"}</span>
              </button>
            </div>
          </div>

          <div className="hero-preview-card">
            <div className="preview-header">
              <span className="preview-dot red" />
              <span className="preview-dot amber" />
              <span className="preview-dot green" />
              <span className="preview-title">Live Detection Preview</span>
            </div>
            <div className="preview-snippet">
              <div className="preview-tag">WhatsApp / Job Board Forward</div>
              <p className="preview-job-title">
                "URGENT: Online Data Entry Clerk (Nairobi) — Earn KES 4,500 Daily!"
              </p>
              <p className="preview-job-body">
                Pay KES 650 registration fee via M-Pesa Till before onboarding. Contact fastonboarding.ke@gmail.com...
              </p>
            </div>
            <div className="preview-score-row">
              <div>
                <span className="pill pill-fraud">HIGH RISK &bull; FRAUDULENT</span>
                <div className="preview-sub">SHAP TreeExplainer Attribution</div>
              </div>
              <div className="preview-pct">84.8%</div>
            </div>
            <div className="preview-bars">
              <div className="pbar-row">
                <span>Vague / Over-Promising Vocabulary</span>
                <span className="impact-pos">+0.1955</span>
              </div>
              <div className="pbar-track">
                <div className="pbar-fill danger" style={{ width: "92%" }} />
              </div>
              <div className="pbar-row">
                <span>Free Email Provider Indicator</span>
                <span className="impact-pos">+0.0915</span>
              </div>
              <div className="pbar-track">
                <div className="pbar-fill danger" style={{ width: "56%" }} />
              </div>
              <div className="pbar-row">
                <span>Imperative Urgency Frequency</span>
                <span className="impact-pos">+0.0377</span>
              </div>
              <div className="pbar-track">
                <div className="pbar-fill danger" style={{ width: "34%" }} />
              </div>
            </div>
            <button
              className="btn btn-outline-dark full-width"
              onClick={() => onSelectPreset("scam_mpesa", true)}
              type="button"
            >
              Run This Sample Live in Scanner &rarr;
            </button>
          </div>
        </div>
      </section>

      <section className="home-section">
        <div className="section-heading">
          <span className="section-kicker">How HireGuard Works</span>
          <h2>Three Steps From Suspicious Link to Clear Evidence</h2>
        </div>

        <div className="steps-grid">
          <div className="feature-card">
            <div className="step-num">01</div>
            <h3>Paste Any Job Advert</h3>
            <p className="muted">
              Copy text from WhatsApp forwards, BrighterMonday, Fuzu, LinkedIn, or SMS — no browser extension or special formatting needed.
            </p>
          </div>
          <div className="feature-card">
            <div className="step-num">02</div>
            <h3>12-Feature Stylometric Screening</h3>
            <p className="muted">
              Our Random Forest classifier evaluates lexical richness, sentence variance, readability, urgency imperatives, and free-email indicators.
            </p>
          </div>
          <div className="feature-card">
            <div className="step-num">03</div>
            <h3>SHAP Explanation &amp; Safe History</h3>
            <p className="muted">
              Inspect exact feature impacts in plain language on every verdict while personal emails and phone numbers are automatically redacted.
            </p>
          </div>
        </div>
      </section>

      <section className="home-section">
        <div className="section-heading">
          <span className="section-kicker">Try Instant Scenarios</span>
          <h2>Test Real-World Kenyan Recruitment Patterns</h2>
        </div>

        <div className="scenarios-grid">
          <div className="scenario-card danger-border-top">
            <div className="scenario-top">
              <span className="pill pill-fraud">Scam Pattern 1</span>
              <span className="muted small">Mobile Money Fee Lure</span>
            </div>
            <h3>Nairobi Data Entry + M-Pesa Registration Fee</h3>
            <p className="muted">
              Promises KES 4,500 daily payouts from a smartphone and requests a KES 650 Till activation fee via Gmail.
            </p>
            <button
              className="btn btn-ghost full-width"
              onClick={() => onSelectPreset("scam_mpesa", true)}
              type="button"
            >
              Test in Scanner &rarr;
            </button>
          </div>

          <div className="scenario-card danger-border-top">
            <div className="scenario-top">
              <span className="pill pill-fraud">Scam Pattern 2</span>
              <span className="muted small">Zero-Experience Urgency</span>
            </div>
            <h3>Immediate Remote Logistics &amp; Package Handler</h3>
            <p className="muted">
              Heavy ALL-CAPS urgency, exclamation density, vague high-salary guarantees, and personal Yahoo contact.
            </p>
            <button
              className="btn btn-ghost full-width"
              onClick={() => onSelectPreset("scam_remote", true)}
              type="button"
            >
              Test in Scanner &rarr;
            </button>
          </div>

          <div className="scenario-card safe-border-top">
            <div className="scenario-top">
              <span className="pill pill-legit">Legitimate Benchmark</span>
              <span className="muted small">Verified Corporate Structure</span>
            </div>
            <h3>Junior Backend Software Engineer (Nairobi)</h3>
            <p className="muted">
              Balanced sentence complexity, concrete technical requirements, standard benefits, and corporate profile.
            </p>
            <button
              className="btn btn-ghost full-width"
              onClick={() => onSelectPreset("legit_safaricom", true)}
              type="button"
            >
              Test in Scanner &rarr;
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
