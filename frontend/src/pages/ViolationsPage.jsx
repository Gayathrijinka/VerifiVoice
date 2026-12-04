import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { SeverityBadge, formatCategoryLabel } from "../components/Badges";

export function ViolationsPage({ agents, refreshToken }) {
  const [agentId, setAgentId] = useState("");
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ total: 0, items: [] });
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .getViolations({ agent_id: agentId, category, severity, page, page_size: 20 })
      .then((res) => {
        if (active) setData(res);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [agentId, category, severity, page, refreshToken]);

  const totalPages = Math.max(1, Math.ceil((data.total || 0) / 20));

  return (
    <div>
      <div className="filter-bar">
        <div className="filter-field">
          <label>Agent</label>
          <select className="select" value={agentId} onChange={(e) => { setAgentId(e.target.value); setPage(1); }}>
            <option value="">All Agents</option>
            {agents.map((ag) => (
              <option key={ag.agent_id} value={ag.agent_id}>{ag.agent_id}</option>
            ))}
          </select>
        </div>
        <div className="filter-field">
          <label>Category</label>
          <select className="select" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}>
            <option value="">All Categories</option>
            <option value="harmful_or_unsafe">Harmful or Unsafe</option>
            <option value="privacy_violation">Privacy Violation</option>
            <option value="confidential_disclosure">Confidential Disclosure</option>
            <option value="misleading_claim">Misleading Claim</option>
            <option value="policy_non_compliance">Policy Non-Compliance</option>
            <option value="procedural_failure">Procedural Failure</option>
          </select>
        </div>
        <div className="filter-field">
          <label>Severity</label>
          <select className="select" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}>
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Violation Ledger ({data.total})</h3>
        </div>
        {loading ? (
          <div className="empty-state">Loading violations...</div>
        ) : data.items.length === 0 ? (
          <div className="empty-state">No violations match the selected filters.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Rule</th>
                    <th>Category</th>
                    <th>Severity</th>
                    <th>Method</th>
                    <th>Confidence</th>
                    <th>Evidence & Explanation</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((v) => (
                    <tr key={v.id}>
                      <td>
                        <div className="mono" style={{ fontWeight: 700 }}>{v.rule_id}</div>
                        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{v.policy_name}</div>
                      </td>
                      <td>{formatCategoryLabel(v.category)}</td>
                      <td><SeverityBadge severity={v.severity} /></td>
                      <td className="mono">{v.detection_method}</td>
                      <td className="mono">
                        {v.confidence_score != null ? `${(v.confidence_score * 100).toFixed(1)}%` : "Rule"}
                      </td>
                      <td>
                        <div style={{ fontSize: 12.5, marginBottom: 4 }}>{v.explanation}</div>
                        <div className="mono" style={{ color: "var(--text-secondary)" }}>"{v.evidence_text}"</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="pagination">
              <span>Page {page} of {totalPages}</span>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn btn-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
                <button type="button" className="btn btn-sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
