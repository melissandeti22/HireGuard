import React, { useEffect, useState } from "react";
import { apiFetch } from "../api";

export default function AdminView({ token, user, onToast }) {
  const [stats, setStats] = useState(null);
  const [users, setUsers] = useState([]);
  const [logs, setLogs] = useState([]);
  const [models, setModels] = useState([]);

  async function loadAdmin() {
    if (!token || user?.role !== "admin") return;
    try {
      const [statsRes, usersRes, logsRes, modelsRes] = await Promise.all([
        apiFetch("/admin/stats", {}, token),
        apiFetch("/admin/users", {}, token),
        apiFetch("/admin/audit-logs?limit=15", {}, token),
        apiFetch("/admin/models", {}, token),
      ]);
      setStats(statsRes);
      setUsers(usersRes.users || []);
      setLogs(logsRes.logs || []);
      setModels(modelsRes.models || []);
    } catch (err) {
      onToast(`Admin load failed: ${err.message}`);
    }
  }

  useEffect(() => {
    loadAdmin();
  }, [token, user?.role]);

  async function handleToggleRole(targetUser) {
    const nextRole = targetUser.role === "admin" ? "job_seeker" : "admin";
    try {
      await apiFetch(
        `/admin/users/${targetUser.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({ role: nextRole }),
        },
        token
      );
      onToast(`Updated ${targetUser.username} to ${nextRole}.`);
      loadAdmin();
    } catch (err) {
      onToast(err.message);
    }
  }

  async function handleActivateModel(modelId) {
    try {
      const res = await apiFetch(
        `/admin/models/${modelId}/activate`,
        { method: "POST" },
        token
      );
      onToast(res.message || "Model version activated.");
      loadAdmin();
    } catch (err) {
      onToast(err.message);
    }
  }

  const summary = stats?.summary || {};
  const benchmarks = stats?.model_info?.benchmarks || {};
  const subsets = stats?.model_info?.subset_benchmarks || {};
  const recentFlagged = stats?.recent_flagged || [];

  return (
    <section className="tab-panel active">
      <div className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">Total Scans</span>
          <strong className="kpi-val">{summary.total_scans ?? 0}</strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Flagged Fraudulent</span>
          <strong className="kpi-val danger-text">
            {summary.fraudulent_scans ?? 0}
          </strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Verified Legitimate</span>
          <strong className="kpi-val safe-text">
            {summary.legitimate_scans ?? 0}
          </strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Fraud Flag Rate</span>
          <strong className="kpi-val">
            {((summary.flagged_rate || 0) * 100).toFixed(1)}%
          </strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Registered Users</span>
          <strong className="kpi-val">{summary.total_users ?? 0}</strong>
        </div>
      </div>

      <div className="grid-two">
        <div className="card">
          <div className="card-header">
            <div>
              <h2>Model Version Registry</h2>
              <p className="muted">
                Registered serialized Random Forest models verified against reference validation checks.
              </p>
            </div>
            <button className="btn btn-ghost" onClick={loadAdmin} type="button">
              Refresh
            </button>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Version Tag</th>
                  <th>Test F1</th>
                  <th>ROC-AUC</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <code>{m.version_tag}</code>
                    </td>
                    <td>{m.f1_score != null ? Number(m.f1_score).toFixed(4) : "-"}</td>
                    <td>{m.roc_auc != null ? Number(m.roc_auc).toFixed(4) : "-"}</td>
                    <td>
                      <span
                        className={`pill ${
                          m.is_active ? "pill-legit" : "pill-fraud"
                        }`}
                      >
                        {m.is_active ? "Active" : "Standby"}
                      </span>
                    </td>
                    <td>
                      {!m.is_active && (
                        <button
                          className="fb-btn"
                          onClick={() => handleActivateModel(m.id)}
                          type="button"
                        >
                          Activate
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h2>Model Benchmarks</h2>
          <p className="muted">
            Held-out test set metrics across baselines and EMSCAD vs. Kenyan subsets.
          </p>
          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>Model / Subset</th>
                  <th>F1-Score</th>
                  <th>Precision</th>
                  <th>Recall</th>
                  <th>ROC-AUC</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(benchmarks).map(([name, m]) => (
                  <tr key={name}>
                    <td>
                      <strong>{name.replace(/_/g, " ").toUpperCase()}</strong>
                    </td>
                    <td>
                      <strong>{Number(m.f1_score).toFixed(4)}</strong>
                    </td>
                    <td>{Number(m.precision).toFixed(4)}</td>
                    <td>{Number(m.recall).toFixed(4)}</td>
                    <td>{Number(m.roc_auc).toFixed(4)}</td>
                  </tr>
                ))}
                {Object.entries(subsets).map(([subName, grp]) =>
                  grp.random_forest ? (
                    <tr key={subName}>
                      <td>
                        <strong>{subName} (RF)</strong>
                      </td>
                      <td>
                        <strong>
                          {Number(grp.random_forest.f1_score).toFixed(4)}
                        </strong>
                      </td>
                      <td>{Number(grp.random_forest.precision).toFixed(4)}</td>
                      <td>{Number(grp.random_forest.recall).toFixed(4)}</td>
                      <td>{Number(grp.random_forest.roc_auc).toFixed(4)}</td>
                    </tr>
                  ) : null
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="card mt-lg">
        <div className="card-header">
          <div>
            <h2>Recent Flagged Postings</h2>
            <p className="muted">
              Latest postings classified as Fraudulent across all users.
            </p>
          </div>
        </div>
        <div className="flagged-list">
          {recentFlagged.length === 0 ? (
            <p className="muted">No fraudulent postings flagged yet.</p>
          ) : (
            recentFlagged.map((r) => (
              <div className="flagged-item" key={r.id}>
                <div className="flagged-item-head">
                  <span>
                    #{r.id} &mdash; {r.title}
                  </span>
                  <span className="danger-text">
                    {(r.fraud_score * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="muted small">
                  Platform: {r.source_platform || "Manual"} &bull;{" "}
                  {new Date(r.created_at).toLocaleString()}
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="grid-two mt-lg">
        <div className="card">
          <h2>User Accounts &amp; Role Management</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>User</th>
                  <th>Provider</th>
                  <th>Role</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>{u.id}</td>
                    <td>
                      <strong>{u.username}</strong>
                      <div className="muted small">{u.email}</div>
                    </td>
                    <td>
                      <code>{u.auth_provider || "local"}</code>
                    </td>
                    <td>{u.role}</td>
                    <td>
                      <button
                        className="fb-btn"
                        onClick={() => handleToggleRole(u)}
                        type="button"
                      >
                        Make {u.role === "admin" ? "Job Seeker" : "Admin"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h2>System Audit Logs</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Target</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td>{new Date(l.created_at).toLocaleTimeString()}</td>
                    <td>#{l.actor_user_id ?? "-"}</td>
                    <td>
                      <code>{l.action}</code>
                    </td>
                    <td>
                      {l.target_type || ""} #{l.target_id || ""}
                    </td>
                    <td className="small">{JSON.stringify(l.details || {})}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
