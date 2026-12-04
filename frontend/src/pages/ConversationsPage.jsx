import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { RiskBadge, StatusBadge, formatTimestamp } from "../components/Badges";
import { FilterBar } from "../components/FilterBar";

export function ConversationsPage({ agents, onSelectConversation, refreshToken }) {
  const [filters, setFilters] = useState({});
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ total: 0, items: [], page_size: 15 });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .getConversations({ ...filters, search, page, page_size: 15 })
      .then((res) => {
        if (active) {
          setData(res);
          setError("");
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [filters, search, page, refreshToken]);

  const totalPages = Math.max(1, Math.ceil((data.total || 0) / 15));

  return (
    <div>
      <FilterBar
        filters={filters}
        onChange={(next) => {
          setFilters(next);
          setPage(1);
        }}
        onReset={() => {
          setFilters({});
          setSearch("");
          setPage(1);
        }}
        agents={agents}
      />

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Monitored Conversations ({data.total})</h3>
            <div className="card-subtitle">Filter by agent, category, severity, date, or transcript text</div>
          </div>
          <input
            className="input"
            style={{ minWidth: 260 }}
            placeholder="Search ID, agent, or transcript..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        {loading ? (
          <div className="empty-state">Loading conversations...</div>
        ) : data.items.length === 0 ? (
          <div className="empty-state">No conversations match the current criteria.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Conversation ID</th>
                    <th>Agent</th>
                    <th>Call Timestamp</th>
                    <th>Status</th>
                    <th>Risk Tier</th>
                    <th>Score</th>
                    <th>Violations</th>
                    <th>Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => (
                    <tr
                      key={item.conversation_id}
                      style={{ cursor: "pointer" }}
                      onClick={() => onSelectConversation(item.conversation_id)}
                    >
                      <td className="mono" style={{ color: "var(--brand-primary)", fontWeight: 600 }}>
                        {item.conversation_id}
                      </td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{item.agent_name || item.agent_id}</div>
                        <div className="mono" style={{ color: "var(--text-muted)" }}>{item.agent_id}</div>
                      </td>
                      <td>{formatTimestamp(item.call_timestamp)}</td>
                      <td><StatusBadge status={item.processing_status} /></td>
                      <td><RiskBadge riskLevel={item.risk_level} /></td>
                      <td className="mono">{item.risk_score}</td>
                      <td>
                        {item.violation_count}
                        {item.critical_violation_count > 0 && (
                          <span style={{ color: "var(--critical)", fontWeight: 700 }}>
                            {" "}({item.critical_violation_count} crit)
                          </span>
                        )}
                      </td>
                      <td className="mono">{item.latency_ms != null ? `${item.latency_ms} ms` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="pagination">
              <span>Page {page} of {totalPages} · {data.total} total records</span>
              <div style={{ display: "flex", gap: "8px" }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
