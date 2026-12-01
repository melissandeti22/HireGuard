import React, { useEffect, useState } from "react";
import { apiFetch } from "../api";

export default function HistoryView({ token, onOpenAuth, onToast }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [verdictFilter, setVerdictFilter] = useState("all");

  async function loadHistory() {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ per_page: "50" });
      if (verdictFilter !== "all") params.set("verdict", verdictFilter);
      if (search.trim()) params.set("q", search.trim());
      const data = await apiFetch(`/history?${params.toString()}`, {}, token);
      setItems(data.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (token) {
      loadHistory();
    }
  }, [token, verdictFilter]);

  async function handleFeedback(id, feedback) {
    try {
      await apiFetch(
        `/history/${id}/feedback`,
        {
          method: "POST",
          body: JSON.stringify({ feedback }),
        },
        token
      );
      onToast(`Saved feedback (${feedback}) for scan #${id}`);
      loadHistory();
    } catch (err) {
      onToast(err.message);
    }
  }

  async function handleDelete(id, title) {
    if (!window.confirm(`Delete scan #${id} ("${title}") from your history?`)) {
      return;
    }
    try {
      await apiFetch(`/history/${id}`, { method: "DELETE" }, token);
      setItems((prev) => prev.filter((row) => row.id !== id));
      onToast(`Deleted scan #${id}.`);
    } catch (err) {
      onToast(err.message);
    }
  }

  const visibleItems = items.filter((row) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      (row.title || "").toLowerCase().includes(q) ||
      (row.company_name || "").toLowerCase().includes(q) ||
      (row.source_platform || "").toLowerCase().includes(q)
    );
  });

  return (
    <section className="tab-panel active">
      <div className="card">
        <div className="card-header">
          <div>
            <h2>My Scan History</h2>
            <p className="muted">
              Review, label, or delete your persisted job fraud evaluations.
            </p>
          </div>
          {token && (
            <div className="history-controls">
              <input
                type="search"
                className="search-input"
                placeholder="Search title or platform..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <select
                className="filter-select"
                value={verdictFilter}
                onChange={(e) => setVerdictFilter(e.target.value)}
              >
                <option value="all">All Verdicts</option>
                <option value="Fraudulent">Fraudulent Only</option>
                <option value="Legitimate">Legitimate Only</option>
              </select>
              <button
                className="btn btn-ghost"
                onClick={loadHistory}
                type="button"
              >
                Refresh
              </button>
            </div>
          )}
        </div>

        {!token ? (
          <div className="empty-state">
            <h3>Sign In to View Your History</h3>
            <p className="muted">
              Sign in with Google or your email account to track and manage your past job scans.
            </p>
            <button
              className="btn btn-primary"
              onClick={() => onOpenAuth("login")}
              type="button"
            >
              Sign In / Continue with Google
            </button>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Job Title</th>
                  <th>Platform</th>
                  <th>Fraud Score</th>
                  <th>Verdict</th>
                  <th>Scanned On</th>
                  <th>Feedback</th>
                  <th>Manage</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan="8" className="muted">
                      Loading scan history...
                    </td>
                  </tr>
                ) : error ? (
                  <tr>
                    <td colSpan="8" className="danger-text">
                      {error}
                    </td>
                  </tr>
                ) : visibleItems.length === 0 ? (
                  <tr>
                    <td colSpan="8" className="muted">
                      No matching scans found.
                    </td>
                  </tr>
                ) : (
                  visibleItems.map((row) => {
                    const isFraud = row.verdict === "Fraudulent";
                    const fb = row.user_feedback || "";
                    return (
                      <tr key={row.id}>
                        <td>#{row.id}</td>
                        <td>
                          <strong>{row.title}</strong>
                        </td>
                        <td>{row.source_platform || "-"}</td>
                        <td>{(row.fraud_score * 100).toFixed(1)}%</td>
                        <td>
                          <span
                            className={`pill ${
                              isFraud ? "pill-fraud" : "pill-legit"
                            }`}
                          >
                            {row.verdict}
                          </span>
                        </td>
                        <td>{new Date(row.created_at).toLocaleString()}</td>
                        <td>
                          <div className="fb-group">
                            <button
                              className={`fb-btn ${
                                fb === "accurate" ? "selected" : ""
                              }`}
                              onClick={() => handleFeedback(row.id, "accurate")}
                              type="button"
                            >
                              Accurate
                            </button>
                            <button
                              className={`fb-btn ${
                                fb === "false_positive" ? "selected" : ""
                              }`}
                              onClick={() =>
                                handleFeedback(row.id, "false_positive")
                              }
                              type="button"
                            >
                              False Pos
                            </button>
                            <button
                              className={`fb-btn ${
                                fb === "false_negative" ? "selected" : ""
                              }`}
                              onClick={() =>
                                handleFeedback(row.id, "false_negative")
                              }
                              type="button"
                            >
                              False Neg
                            </button>
                          </div>
                        </td>
                        <td>
                          <button
                            className="fb-btn danger-text"
                            onClick={() => handleDelete(row.id, row.title)}
                            type="button"
                          >
                            Delete
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
