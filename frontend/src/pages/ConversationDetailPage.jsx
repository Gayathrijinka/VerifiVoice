import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import {
  RiskBadge,
  SeverityBadge,
  StatusBadge,
  formatCategoryLabel,
  formatTimestamp,
} from "../components/Badges";

export function ConversationDetailPage({ conversationId, onBack, onRetried }) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retrying, setRetrying] = useState(false);

  const load = () => {
    setLoading(true);
    api
      .getConversationDetail(conversationId)
      .then((res) => {
        setDetail(res);
        setError("");
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [conversationId]);

  const handleRetry = async () => {
    setRetrying(true);
    try {
      await api.retryConversation(conversationId);
      load();
      onRetried?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setRetrying(false);
    }
  };

  if (loading) return <div className="empty-state">Loading conversation detail...</div>;
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!detail) return null;

  const flaggedTurns = new Set(
    (detail.violations || []).map((v) => v.turn_index).filter((idx) => idx !== null && idx !== undefined)
  );

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
        <button type="button" className="btn" onClick={onBack}>
          ← Back to List
        </button>
        {detail.processing_status === "FAILED" && (
          <button type="button" className="btn btn-primary" disabled={retrying} onClick={handleRetry}>
            {retrying ? "Retrying..." : "Retry Failed Audit"}
          </button>
        )}
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-header">
          <div>
            <h2 className="card-title mono" style={{ fontSize: 17 }}>{detail.conversation_id}</h2>
            <div className="card-subtitle">
              Agent: {detail.agent_name || detail.agent_id} ({detail.agent_id}) · Call Time: {formatTimestamp(detail.call_timestamp)} · Language: {detail.detected_language}
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <StatusBadge status={detail.processing_status} />
            <RiskBadge riskLevel={detail.risk_level} />
            <span className="badge badge-neutral mono">Score: {detail.risk_score}/100</span>
          </div>
        </div>

        {detail.error_message && (
          <div className="alert alert-error" style={{ marginBottom: 0 }}>
            <strong>Processing Notice:</strong> {detail.error_message}
          </div>
        )}
      </div>

      <div className="two-col-grid">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Segmented Transcript ({detail.turns?.length || 0} turns)</h3>
          </div>
          {detail.turns?.length ? (
            <div className="turn-list">
              {detail.turns.map((turn) => {
                const isFlagged = flaggedTurns.has(turn.turn_index);
                return (
                  <div key={turn.turn_index} className={`turn-item ${isFlagged ? "flagged" : ""}`}>
                    <div className="turn-meta">
                      <span style={{ fontWeight: 700, textTransform: "uppercase" }}>
                        #{turn.turn_index + 1} · {turn.speaker}
                      </span>
                      {isFlagged && <span className="badge badge-critical">Violation Trigger</span>}
                    </div>
                    <div style={{ fontSize: 13.5 }}>{turn.text}</div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="empty-state">
              No valid turns extracted. Raw input: <span className="mono">{JSON.stringify(detail.raw_transcript)}</span>
            </div>
          )}
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Detected Violations ({detail.violations?.length || 0})</h3>
            </div>
            {detail.violations?.length ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                {detail.violations.map((v, i) => (
                  <div
                    key={`${v.rule_id}-${i}`}
                    style={{
                      border: "1px solid var(--border-subtle)",
                      borderRadius: 8,
                      padding: 12,
                      background: "#fafafa",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8, marginBottom: 6 }}>
                      <span style={{ fontWeight: 700 }}>
                        <span className="mono">{v.rule_id}</span> · {v.policy_name}
                      </span>
                      <SeverityBadge severity={v.severity} />
                    </div>
                    <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 6 }}>
                      Category: {formatCategoryLabel(v.category)} · Method: <span className="mono">{v.detection_method}</span>
                      {v.confidence_score != null
                        ? ` · Calibrated Confidence: ${(v.confidence_score * 100).toFixed(1)}%`
                        : " · Confidence: N/A (Deterministic Rule)"}
                    </div>
                    <div style={{ fontSize: 13, marginBottom: 6 }}>
                      <strong>Explanation:</strong> {v.explanation}
                    </div>
                    <div
                      className="mono"
                      style={{
                        background: "#ffffff",
                        border: "1px solid var(--border-subtle)",
                        padding: "6px 8px",
                        borderRadius: 6,
                      }}
                    >
                      Evidence: "{v.evidence_text}"
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state">No policy or safety violations detected.</div>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Invariant Verification Gate</h3>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Invariant</th>
                    <th>Result</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {(detail.invariant_checks || []).map((chk) => (
                    <tr key={chk.invariant_id}>
                      <td className="mono">{chk.invariant_id}</td>
                      <td style={{ fontWeight: 600 }}>{chk.name}</td>
                      <td>
                        <span className={`badge ${chk.passed ? "badge-safe" : "badge-critical"}`}>
                          {chk.passed ? "PASS" : "BREACH"}
                        </span>
                      </td>
                      <td style={{ fontSize: 12 }}>{chk.details}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
