import React, { useEffect, useState } from "react";
import {
  apiFetch,
  buildPlainEnglishSummary,
  MAX_CHAR_LENGTH,
  MIN_CHAR_LENGTH,
  PRESETS,
} from "../api";

const EMPTY_FORM = {
  title: "",
  source_platform: "Manual Paste",
  company_profile: "",
  description: "",
  requirements: "",
  benefits: "",
};

export default function ScannerView({
  token,
  pendingPreset,
  onClearPendingPreset,
  onToast,
}) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");
  const [result, setResult] = useState(null);

  const combinedLength = [
    form.title,
    form.description,
    form.requirements,
    form.benefits,
    form.company_profile,
  ]
    .map((s) => s.trim())
    .filter(Boolean)
    .join("\n").length;

  const isLengthValid =
    combinedLength >= MIN_CHAR_LENGTH && combinedLength <= MAX_CHAR_LENGTH;

  async function runAnalysis(payload) {
    setFormError("");
    const totalChars = [
      payload.title,
      payload.description,
      payload.requirements,
      payload.benefits,
      payload.company_profile,
    ]
      .map((s) => (s || "").trim())
      .filter(Boolean)
      .join("\n").length;

    if (totalChars < MIN_CHAR_LENGTH) {
      setFormError(
        `Please enter at least ${MIN_CHAR_LENGTH} total characters (currently ${totalChars}).`
      );
      return;
    }
    if (totalChars > MAX_CHAR_LENGTH) {
      setFormError(
        `Submission exceeds the ${MAX_CHAR_LENGTH.toLocaleString()} character limit (currently ${totalChars.toLocaleString()}).`
      );
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiFetch(
        "/analyze",
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
        token
      );
      setResult(res);
      onToast(
        `Scan #${res.analysis_id} complete: ${res.verdict} (${(
          res.fraud_score * 100
        ).toFixed(1)}%)`
      );
    } catch (err) {
      setFormError(err.message);
      onToast(`Error: ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  }

  function applyPreset(key, autoRun = false) {
    const p = PRESETS[key];
    if (!p) return;
    const nextForm = { ...p };
    setForm(nextForm);
    setFormError("");
    if (autoRun) {
      runAnalysis(nextForm);
    }
  }

  useEffect(() => {
    if (pendingPreset?.key) {
      applyPreset(pendingPreset.key, pendingPreset.autoRun);
      onClearPendingPreset();
    }
  }, [pendingPreset]);

  function handleSubmit(e) {
    e.preventDefault();
    runAnalysis(form);
  }

  async function handleCopyReport() {
    if (!result) return;
    const top = (result.top_indicators || [])
      .map(
        (i) =>
          `- ${i.label}: ${i.impact >= 0 ? "+" : ""}${i.impact.toFixed(4)} (${
            i.explanation || ""
          })`
      )
      .join("\n");
    const summary = `HireGuard Fraud Report (#${result.analysis_id})
Verdict: ${result.verdict} (${result.risk_band} Risk — ${(
      result.fraud_score * 100
    ).toFixed(1)}%)
Model: ${result.model_version} (${result.explainer_backend})
Top SHAP Drivers:
${top}`;
    await navigator.clipboard.writeText(summary).catch(() => {});
    onToast("Fraud report copied to clipboard.");
  }

  const isFraud = result?.verdict === "Fraudulent";
  const pct = result ? (result.fraud_score * 100).toFixed(1) : "0.0";
  const threshPct = result ? (result.decision_threshold * 100).toFixed(0) : "50";
  const circumference = 314.16;
  const dashOffset = result
    ? circumference * (1 - Math.min(1, Math.max(0, result.fraud_score)))
    : circumference;

  const indicators = result?.top_indicators || [];
  const maxAbs = Math.max(0.01, ...indicators.map((i) => Math.abs(i.impact)));

  return (
    <section className="tab-panel active">
      <div className="grid-two">
        <div className="card">
          <div className="card-header">
            <div>
              <h2>Analyze Job Posting</h2>
              <p className="muted">
                Paste job details below or load a sample scenario to inspect fraud probability and SHAP drivers.
              </p>
            </div>
            <div className="preset-group">
              <button
                className="btn btn-chip btn-chip-danger"
                onClick={() => applyPreset("scam_mpesa", false)}
                type="button"
              >
                M-Pesa Scam
              </button>
              <button
                className="btn btn-chip btn-chip-danger"
                onClick={() => applyPreset("scam_remote", false)}
                type="button"
              >
                Urgency Scam
              </button>
              <button
                className="btn btn-chip btn-chip-safe"
                onClick={() => applyPreset("legit_safaricom", false)}
                type="button"
              >
                Legit Role
              </button>
            </div>
          </div>

          <form className="form-stack" onSubmit={handleSubmit}>
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="jobTitle">Job Title *</label>
                <input
                  id="jobTitle"
                  type="text"
                  placeholder="e.g., Data Entry Clerk or Backend Software Engineer"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  required
                />
              </div>
              <div className="form-group">
                <label htmlFor="sourcePlatform">Source Platform</label>
                <select
                  id="sourcePlatform"
                  value={form.source_platform}
                  onChange={(e) =>
                    setForm({ ...form, source_platform: e.target.value })
                  }
                >
                  <option value="Manual Paste">Manual Paste</option>
                  <option value="WhatsApp / Telegram">WhatsApp / Telegram Forward</option>
                  <option value="BrighterMonday Kenya">BrighterMonday Kenya</option>
                  <option value="Fuzu">Fuzu</option>
                  <option value="MyJobMag">MyJobMag</option>
                </select>
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="companyProfile">Company Name / Profile</label>
              <input
                id="companyProfile"
                type="text"
                placeholder="e.g., Safaricom PLC (or leave blank if undisclosed)"
                value={form.company_profile}
                onChange={(e) =>
                  setForm({ ...form, company_profile: e.target.value })
                }
              />
            </div>

            <div className="form-group">
              <div className="label-row">
                <label htmlFor="jobDescription">
                  Job Description &amp; Contact Instructions *
                </label>
                <span
                  className={`small ${
                    combinedLength === 0
                      ? "muted"
                      : isLengthValid
                      ? "safe-text"
                      : "danger-text"
                  }`}
                >
                  {combinedLength.toLocaleString()} / {MAX_CHAR_LENGTH.toLocaleString()} chars (min {MIN_CHAR_LENGTH})
                </span>
              </div>
              <textarea
                id="jobDescription"
                rows="6"
                placeholder="Paste the full job advert text, salary claims, application fees, email addresses, or phone contacts..."
                value={form.description}
                onChange={(e) =>
                  setForm({ ...form, description: e.target.value })
                }
                required
              />
            </div>

            <details className="optional-fields">
              <summary>+ Add Optional Requirements &amp; Benefits Sections</summary>
              <div className="form-row mt-sm">
                <div className="form-group">
                  <label htmlFor="jobRequirements">Requirements</label>
                  <textarea
                    id="jobRequirements"
                    rows="3"
                    placeholder="Qualifications, years of experience, skills..."
                    value={form.requirements}
                    onChange={(e) =>
                      setForm({ ...form, requirements: e.target.value })
                    }
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="jobBenefits">Benefits &amp; Compensation</label>
                  <textarea
                    id="jobBenefits"
                    rows="3"
                    placeholder="Salary range, medical cover, allowances..."
                    value={form.benefits}
                    onChange={(e) =>
                      setForm({ ...form, benefits: e.target.value })
                    }
                  />
                </div>
              </div>
            </details>

            {formError && <div className="error-box">{formError}</div>}

            <div className="form-actions">
              <button
                className="btn btn-ghost"
                onClick={() => {
                  setForm(EMPTY_FORM);
                  setFormError("");
                }}
                type="button"
              >
                Clear Form
              </button>
              <button
                className="btn btn-primary"
                disabled={submitting}
                type="submit"
              >
                {submitting ? "Analyzing Stylometry..." : "Run Fraud Analysis"}
              </button>
            </div>
            <p className="privacy-note">
              Privacy Shield: Emails and phone numbers are automatically redacted before database storage.
            </p>
          </form>
        </div>

        <div className="card">
          {!result ? (
            <div className="empty-state">
              <div className="empty-icon">RF</div>
              <h3>Ready to Screen a Job Listing</h3>
              <p className="muted">
                Submit any job posting on the left — or click one of the preset buttons — to view the Random Forest risk gauge, safety guidance, and SHAP feature attributions.
              </p>
            </div>
          ) : (
            <div>
              <div className={`verdict-banner ${isFraud ? "fraud" : "legit"}`}>
                <div className="verdict-copy">
                  <span className="badge">{result.risk_band} Risk</span>
                  <h2>{result.verdict}</h2>
                  <p className="muted">
                    {isFraud
                      ? `Tree-vote probability (${pct}%) exceeds the ${threshPct}% fraud threshold.`
                      : `Tree-vote probability (${pct}%) is within safe bounds (< ${threshPct}%).`}
                  </p>
                </div>

                <div className="gauge-wrap" aria-label="Fraud probability gauge">
                  <svg className="radial-gauge" viewBox="0 0 120 120">
                    <circle className="gauge-bg" cx="60" cy="60" r="50" />
                    <circle
                      className="gauge-arc"
                      cx="60"
                      cy="60"
                      r="50"
                      strokeDasharray={circumference}
                      strokeDashoffset={dashOffset}
                      style={{ stroke: isFraud ? "#dc2626" : "#059669" }}
                    />
                  </svg>
                  <div className="gauge-center">
                    <span className="score-value">{pct}%</span>
                    <span className="score-label">Fraud Score</span>
                  </div>
                </div>
              </div>

              <div className="advice-box">
                {isFraud ? (
                  <>
                    <strong>Safety Recommendation:</strong> Do <strong>not</strong> send M-Pesa registration fees, deposits, or national ID scans. Verify whether the employer has an official corporate domain rather than a free Gmail/Yahoo address.
                  </>
                ) : (
                  <>
                    <strong>Verification Tip:</strong> Stylometric indicators align with legitimate job listings. Still confirm the role on the employer's official careers page before sharing sensitive personal documents.
                  </>
                )}
              </div>

              <div className="advice-box">
                <p style={{ margin: 0, fontSize: "0.9rem" }}>
                  {buildPlainEnglishSummary(result)}
                </p>
              </div>

              <div className="meta-strip">
                <span>
                  <strong>Scan ID:</strong> #{result.analysis_id}
                </span>
                <span>
                  <strong>Model:</strong> <code>{result.model_version}</code>
                </span>
                <span>
                  <strong>Latency:</strong> {result.inference_ms} ms
                </span>
                <button
                  className="btn-link"
                  onClick={handleCopyReport}
                  type="button"
                >
                  Copy Report
                </button>
              </div>

              <div className="section-block">
                <h3>Top Stylometric Drivers (SHAP Attribution)</h3>
                <p className="muted small">
                  Red bars increase fraud risk; green bars support a legitimate classification.
                </p>
                <div className="shap-list">
                  {indicators.map((item) => {
                    const pos = item.impact >= 0;
                    const widthPct = Math.min(
                      100,
                      (Math.abs(item.impact) / maxAbs) * 100
                    ).toFixed(1);
                    return (
                      <div className="shap-item" key={item.feature}>
                        <div className="shap-top">
                          <span>{item.label}</span>
                          <span className={pos ? "impact-pos" : "impact-neg"}>
                            {pos ? "+" : ""}
                            {item.impact.toFixed(4)}
                          </span>
                        </div>
                        <div className="shap-sub">
                          <span>
                            Signal: <code>{item.feature}</code>
                          </span>
                          <span>
                            Observed: <strong>{item.value}</strong>
                          </span>
                        </div>
                        {item.explanation && (
                          <p className="muted small" style={{ marginBottom: "0.4rem" }}>
                            {item.explanation}
                          </p>
                        )}
                        <div className="shap-bar-bg">
                          <div
                            className={`shap-bar-fill ${
                              pos ? "fill-pos" : "fill-neg"
                            }`}
                            style={{ width: `${widthPct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <details className="section-block vector-details">
                <summary>Inspect All 12 Extracted Stylometric Features</summary>
                <div className="table-wrap">
                  <table className="data-table compact">
                    <thead>
                      <tr>
                        <th>Feature Key</th>
                        <th>Extracted Value</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(result.feature_vector || {}).map(
                        ([k, v]) => (
                          <tr key={k}>
                            <td>
                              <code>{k}</code>
                            </td>
                            <td>{v}</td>
                          </tr>
                        )
                      )}
                    </tbody>
                  </table>
                </div>
              </details>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
