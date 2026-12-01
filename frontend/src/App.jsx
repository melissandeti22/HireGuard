import React, { useEffect, useState } from "react";
import { apiFetch } from "./api";
import AdminView from "./components/AdminView.jsx";
import AuthModal from "./components/AuthModal.jsx";
import HistoryView from "./components/HistoryView.jsx";
import HomeView from "./components/HomeView.jsx";
import Navbar from "./components/Navbar.jsx";
import ScannerView from "./components/ScannerView.jsx";

export default function App() {
  const [activeTab, setActiveTab] = useState("home");
  const [token, setToken] = useState(() => localStorage.getItem("hg_token"));
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("hg_user") || "null");
    } catch {
      return null;
    }
  });
  const [health, setHealth] = useState(null);
  const [authModal, setAuthModal] = useState({ open: false, mode: "login" });
  const [pendingPreset, setPendingPreset] = useState(null);
  const [toast, setToast] = useState("");

  function showToast(msg) {
    setToast(msg);
  }

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 3400);
    return () => clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    apiFetch("/health")
      .then(setHealth)
      .catch(() => setHealth({ status: "degraded", database: { dialect: "offline" } }));
  }, []);

  function handleSwitchTab(tab) {
    setActiveTab(tab);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleSelectPreset(key, autoRun = true) {
    setPendingPreset({ key, autoRun });
    handleSwitchTab("scanner");
  }

  function handleAuthSuccess(newToken, newUser, message) {
    setToken(newToken);
    setUser(newUser);
    localStorage.setItem("hg_token", newToken);
    localStorage.setItem("hg_user", JSON.stringify(newUser));
    setAuthModal({ open: false, mode: "login" });
    showToast(message || `Welcome, ${newUser.username}!`);
  }

  function handleLogout() {
    setToken(null);
    setUser(null);
    localStorage.removeItem("hg_token");
    localStorage.removeItem("hg_user");
    handleSwitchTab("home");
    showToast("Signed out.");
  }

  return (
    <>
      <Navbar
        activeTab={activeTab}
        onSwitchTab={handleSwitchTab}
        user={user}
        health={health}
        onOpenAuth={(mode) => setAuthModal({ open: true, mode })}
        onLogout={handleLogout}
      />

      {activeTab === "home" && (
        <HomeView
          user={user}
          onStartScan={() => handleSwitchTab("scanner")}
          onOpenAuth={(mode) => setAuthModal({ open: true, mode })}
          onSelectPreset={handleSelectPreset}
        />
      )}

      {activeTab !== "home" && (
        <main className="container">
          {activeTab === "scanner" && (
            <ScannerView
              token={token}
              pendingPreset={pendingPreset}
              onClearPendingPreset={() => setPendingPreset(null)}
              onToast={showToast}
            />
          )}
          {activeTab === "history" && (
            <HistoryView
              token={token}
              onOpenAuth={(mode) => setAuthModal({ open: true, mode })}
              onToast={showToast}
            />
          )}
          {activeTab === "admin" && user?.role === "admin" && (
            <AdminView token={token} user={user} onToast={showToast} />
          )}
        </main>
      )}

      <AuthModal
        open={authModal.open}
        initialMode={authModal.mode}
        onClose={() => setAuthModal({ ...authModal, open: false })}
        onSuccess={handleAuthSuccess}
      />

      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </>
  );
}
