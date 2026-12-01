import React from "react";

export default function Navbar({
  activeTab,
  onSwitchTab,
  user,
  health,
  onOpenAuth,
  onLogout,
}) {
  const initial = (user?.username || "U")[0].toUpperCase();

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <a
          href="#home"
          className="brand"
          onClick={(e) => {
            e.preventDefault();
            onSwitchTab("home");
          }}
        >
          <div className="brand-logo" aria-hidden="true">
            <svg
              width="22"
              height="22"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
          </div>
          <div>
            <span className="brand-name">HireGuard</span>
            <span className="brand-tag">Explainable Job Fraud Shield</span>
          </div>
        </a>

        <nav className="nav-links" aria-label="Primary navigation">
          <button
            className={`nav-btn ${activeTab === "home" ? "active" : ""}`}
            onClick={() => onSwitchTab("home")}
            type="button"
          >
            Home
          </button>
          <button
            className={`nav-btn ${activeTab === "scanner" ? "active" : ""}`}
            onClick={() => onSwitchTab("scanner")}
            type="button"
          >
            Job Scanner
          </button>
          <button
            className={`nav-btn ${activeTab === "history" ? "active" : ""}`}
            onClick={() => onSwitchTab("history")}
            type="button"
          >
            Scan History
          </button>
          {user?.role === "admin" && (
            <button
              className={`nav-btn ${activeTab === "admin" ? "active" : ""}`}
              onClick={() => onSwitchTab("admin")}
              type="button"
            >
              Admin
            </button>
          )}
        </nav>

        <div className="topbar-right">
          <div
            className={`health-pill ${
              health?.status === "healthy" ? "healthy" : "degraded"
            }`}
            title={
              health?.model?.version
                ? `Active model: ${health.model.version}`
                : "Backend API status"
            }
          >
            <span className="dot" />
            <span>
              {health
                ? `${health.status.toUpperCase()} • ${health.database?.dialect || "db"}`
                : "Connecting..."}
            </span>
          </div>

          <div className="auth-area">
            {user ? (
              <>
                <span className="user-chip">
                  {user.avatar_url ? (
                    <img
                      className="avatar-img"
                      src={user.avatar_url}
                      alt=""
                      referrerPolicy="no-referrer"
                    />
                  ) : (
                    <span className="avatar-fallback">{initial}</span>
                  )}
                  {user.username}
                </span>
                <button
                  className="btn btn-outline btn-sm"
                  onClick={onLogout}
                  type="button"
                >
                  Sign Out
                </button>
              </>
            ) : (
              <button
                className="btn btn-primary btn-sm"
                onClick={() => onOpenAuth("login")}
                type="button"
              >
                Sign In / Google
              </button>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
