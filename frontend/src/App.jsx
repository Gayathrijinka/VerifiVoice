import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  FileCheck2,
  History,
  MessageSquareText,
  Plus,
  RefreshCw,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { api } from "./services/api";
import { IngestModal } from "./components/IngestModal";
import { OverviewPage } from "./pages/OverviewPage";
import { ConversationsPage } from "./pages/ConversationsPage";
import { ConversationDetailPage } from "./pages/ConversationDetailPage";
import { ViolationsPage } from "./pages/ViolationsPage";
import { PoliciesPage } from "./pages/PoliciesPage";
import { AuditHistoryPage } from "./pages/AuditHistoryPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { SettingsPage } from "./pages/SettingsPage";

const NAV_ITEMS = [
  { id: "overview", label: "Dashboard Overview", icon: Activity },
  { id: "conversations", label: "Conversations", icon: MessageSquareText },
  { id: "violations", label: "Violations", icon: AlertTriangle },
  { id: "policies", label: "Policy Rules", icon: ShieldCheck },
  { id: "history", label: "Audit History", icon: History },
  { id: "analytics", label: "Analytics & Reports", icon: BarChart3 },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [selectedConversationId, setSelectedConversationId] = useState(null);
  const [summary, setSummary] = useState(null);
  const [filters, setFilters] = useState({});
  const [refreshToken, setRefreshToken] = useState(0);
  const [ingestOpen, setIngestOpen] = useState(false);
  const [health, setHealth] = useState(null);
  const [apiError, setApiError] = useState("");

  const refreshData = useCallback(() => {
    api
      .getAnalyticsSummary(filters)
      .then((res) => {
        setSummary(res);
        setApiError("");
      })
      .catch((err) => setApiError(err.message));

    api
      .getHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, [filters]);

  useEffect(() => {
    refreshData();
  }, [refreshData, refreshToken]);

  const handleSelectConversation = (convId) => {
    setSelectedConversationId(convId);
  };

  const handleNavClick = (tabId) => {
    setSelectedConversationId(null);
    setActiveTab(tabId);
  };

  const triggerReload = () => setRefreshToken((t) => t + 1);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark">
            <FileCheck2 size={18} />
          </div>
          <div>
            <div className="brand-title">VerifiVoice</div>
            <div className="brand-sub">Safety & Invariant Platform</div>
          </div>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = !selectedConversationId && activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => handleNavClick(item.id)}
              >
                <Icon size={16} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div>
            Engine: {health ? (
              <span style={{ color: "#34d399", fontWeight: 600 }}>Online ({health.active_policies} rules)</span>
            ) : (
              <span style={{ color: "#f87171" }}>Connecting...</span>
            )}
          </div>
          <div style={{ marginTop: 4 }}>Scale Target: 100k calls/day</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-title">
            <h1>
              {selectedConversationId
                ? "Conversation Audit Detail"
                : NAV_ITEMS.find((n) => n.id === activeTab)?.label || "VerifiVoice"}
            </h1>
            <p>Continuous safety monitoring, policy verification, and formal invariant enforcement</p>
          </div>
          <div className="topbar-actions">
            <button type="button" className="btn" onClick={triggerReload}>
              <RefreshCw size={14} />
              Refresh
            </button>
            <button type="button" className="btn btn-primary" onClick={() => setIngestOpen(true)}>
              <Plus size={14} />
              Submit Conversation
            </button>
          </div>
        </header>

        <main className="content-wrap">
          {apiError && (
            <div className="alert alert-error">
              Backend communication error: {apiError}
            </div>
          )}

          {selectedConversationId ? (
            <ConversationDetailPage
              conversationId={selectedConversationId}
              onBack={() => setSelectedConversationId(null)}
              onRetried={triggerReload}
            />
          ) : activeTab === "overview" ? (
            <OverviewPage
              summary={summary}
              filters={filters}
              onFilterChange={setFilters}
              onResetFilters={() => setFilters({})}
              onSelectConversation={handleSelectConversation}
            />
          ) : activeTab === "conversations" ? (
            <ConversationsPage
              agents={summary?.agent_performance || []}
              onSelectConversation={handleSelectConversation}
              refreshToken={refreshToken}
            />
          ) : activeTab === "violations" ? (
            <ViolationsPage
              agents={summary?.agent_performance || []}
              refreshToken={refreshToken}
            />
          ) : activeTab === "policies" ? (
            <PoliciesPage />
          ) : activeTab === "history" ? (
            <AuditHistoryPage
              onSelectConversation={handleSelectConversation}
              refreshToken={refreshToken}
            />
          ) : activeTab === "analytics" ? (
            <AnalyticsPage summary={summary} />
          ) : (
            <SettingsPage />
          )}
        </main>
      </div>

      <IngestModal
        open={ingestOpen}
        onClose={() => setIngestOpen(false)}
        onIngested={triggerReload}
      />
    </div>
  );
}
