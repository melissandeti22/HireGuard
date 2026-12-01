import React, { useEffect, useRef, useState } from "react";
import { apiFetch } from "../api";

export default function AuthModal({
  open,
  initialMode = "login",
  onClose,
  onSuccess,
}) {
  const [mode, setMode] = useState(initialMode);
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [googleConfig, setGoogleConfig] = useState({
    google_enabled: false,
    google_client_id: null,
  });
  const [showSetupHelp, setShowSetupHelp] = useState(false);
  const googleSlotRef = useRef(null);

  useEffect(() => {
    setMode(initialMode);
    setError("");
  }, [initialMode, open]);

  useEffect(() => {
    if (!open) return;
    let active = true;

    async function setupGoogle() {
      try {
        const cfg = await apiFetch("/auth/config");
        if (!active) return;
        setGoogleConfig(cfg);
        if (
          cfg.google_enabled &&
          cfg.google_client_id &&
          window.google?.accounts?.id &&
          googleSlotRef.current
        ) {
          window.google.accounts.id.initialize({
            client_id: cfg.google_client_id,
            callback: async (response) => {
              if (!response?.credential) return;
              try {
                const res = await apiFetch("/auth/google", {
                  method: "POST",
                  body: JSON.stringify({ credential: response.credential }),
                });
                onSuccess(
                  res.access_token,
                  res.user,
                  `Signed in with Google as ${res.user.username}`
                );
              } catch (err) {
                setError(err.message);
              }
            },
          });
          googleSlotRef.current.innerHTML = "";
          window.google.accounts.id.renderButton(googleSlotRef.current, {
            theme: "outline",
            size: "large",
            width: 360,
            text: "continue_with",
          });
        }
      } catch (_) {
        // Fallback button handles unconfigured Google OAuth
      }
    }

    setupGoogle();
    return () => {
      active = false;
    };
  }, [open]);

  if (!open) return null;

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const endpoint = mode === "register" ? "/auth/register" : "/auth/login";
      const payload =
        mode === "register" ? { username, email, password } : { email, password };
      const res = await apiFetch(endpoint, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      onSuccess(res.access_token, res.user, `Welcome, ${res.user.username}!`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="authModalTitle"
    >
      <div className="modal-card">
        <div className="modal-header">
          <h2 id="authModalTitle">
            {mode === "register"
              ? "Create HireGuard Account"
              : "Sign In to HireGuard"}
          </h2>
          <button
            className="btn-icon"
            onClick={onClose}
            type="button"
            aria-label="Close"
          >
            &times;
          </button>
        </div>

        <div className="google-auth-section">
          <div ref={googleSlotRef} className="google-btn-slot" />
          {!googleConfig.google_enabled && (
            <button
              className="btn btn-google-modal full-width"
              onClick={() => setShowSetupHelp((v) => !v)}
              type="button"
            >
              <span>Continue with Google</span>
            </button>
          )}
          {showSetupHelp && (
            <div className="setup-notice">
              <strong>Enable One-Click Google Sign-In:</strong>
              <ol>
                <li>
                  Add Authorized JavaScript Origins <code>http://127.0.0.1:5000</code> and{" "}
                  <code>http://127.0.0.1:5173</code> in Google Cloud Console.
                </li>
                <li>
                  Set <code>GOOGLE_CLIENT_ID</code> in <code>.env</code> and restart Flask.
                </li>
              </ol>
            </div>
          )}
        </div>

        <div className="divider-or">
          <span>or continue with email</span>
        </div>

        <div className="auth-switch">
          <button
            className={`switch-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => setMode("login")}
            type="button"
          >
            Sign In
          </button>
          <button
            className={`switch-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => setMode("register")}
            type="button"
          >
            Create Account
          </button>
        </div>

        <form className="form-stack" onSubmit={handleSubmit}>
          {mode === "register" && (
            <div className="form-group">
              <label htmlFor="authUsername">Username</label>
              <input
                id="authUsername"
                type="text"
                placeholder="e.g., melissa_ke"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            </div>
          )}
          <div className="form-group">
            <label htmlFor="authEmail">Email Address</label>
            <input
              id="authEmail"
              type="email"
              placeholder="name@gmail.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div className="form-group">
            <label htmlFor="authPassword">Password (min 8 characters)</label>
            <input
              id="authPassword"
              type="password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          {error && <div className="error-box">{error}</div>}
          <button
            className="btn btn-primary full-width"
            disabled={submitting}
            type="submit"
          >
            {submitting
              ? "Please wait..."
              : mode === "register"
              ? "Create Account"
              : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}
