import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { RiskBadge, StatusBadge, formatTimestamp } from "../components/Badges";

export function AuditHistoryPage({ onSelectConversation, refreshToken }) {
  const [statusFilter, setStatusFilter] = useState("");
  const [audits, setAudits] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .getConversations({ processing_status: statusFilter, page: 1, page_size: 50 })
      .then((res) => setAudits(res.items || []))
      .finally(() => setLoading(false));
  }, [statusFilter, refreshToken]);

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h3 className="card-title">Audit Execution History & Status Trail</h3>
          <div className="card-subtitle">Includes completed audits, rejected invalid inputs, and recoverable failures</div>
        </div>
        <select className="select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All Processing Statuses</option>
          <option value="COMPLETED">COMPLETED</option>
          <option value="REJECTED_INVALID">REJECTED_INVALID</option>
          <option value="FAILED">FAILED</option>
        </select>
      </div>

      {loading ? (
        <div className="empty-state">Loading audit trail...</div>
      ) : audits.length === 0 ? (
        <div className="empty-state">No audit records found.</div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Conversation ID</th>
                <th>Agent</th>
                <th>Status</th>
                <th>Risk</th>
                <th>Invariants</th>
                <th>Latency</th>
                <th>Audited At</th>
                <th>Diagnostics</th>
              </tr>
            </thead>
            <tbody>
              {audits.map((a) => {
                const allPassed = (a.invariant_checks || []).every((c) => c.passed);
                return (
                  <tr
                    key={a.conversation_id}
                    style={{ cursor: "pointer" }}
                    onClick={() => onSelectConversation(a.conversation_id)}
                  >
                    <td className="mono" style={{ color: "var(--brand-primary)", fontWeight: 600 }}>
                      {a.conversation_id}
                    </td>
                    <td className="mono">{a.agent_id}</td>
                    <td><StatusBadge status={a.processing_status} /></td>
                    <td><RiskBadge riskLevel={a.risk_level} /></td>
                    <td>
                      <span className={`badge ${allPassed ? "badge-safe" : "badge-critical"}`}>
                        {allPassed ? `${a.invariant_checks.length} Passed` : "Breach"}
                      </span>
                    </td>
                    <td className="mono">{a.latency_ms != null ? `${a.latency_ms} ms` : "—"}</td>
                    <td>{formatTimestamp(a.audited_at)}</td>
                    <td style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                      {a.error_message || `${a.violation_count} violation(s)`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
