import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { SeverityBadge, formatCategoryLabel } from "../components/Badges";

export function PoliciesPage() {
  const [policies, setPolicies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");

  const load = () => {
    setLoading(true);
    api
      .getPolicies()
      .then((res) => setPolicies(res))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const togglePolicy = async (policy) => {
    const updated = await api.updatePolicy(policy.rule_id, { enabled: !policy.enabled });
    setPolicies((prev) => prev.map((p) => (p.rule_id === updated.rule_id ? updated : p)));
    setMessage(`Updated ${updated.rule_id}: ${updated.enabled ? "Enabled" : "Disabled"}`);
  };

  const changeSeverity = async (policy, severity) => {
    const updated = await api.updatePolicy(policy.rule_id, { severity });
    setPolicies((prev) => prev.map((p) => (p.rule_id === updated.rule_id ? updated : p)));
    setMessage(`Updated ${updated.rule_id} severity to ${updated.severity}`);
  };

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h3 className="card-title">Policy Configuration Registry</h3>
          <div className="card-subtitle">Toggle enforcement or adjust severity thresholds for future audits</div>
        </div>
      </div>

      {message && <div className="alert alert-success">{message}</div>}

      {loading ? (
        <div className="empty-state">Loading policies...</div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Rule ID</th>
                <th>Policy Name</th>
                <th>Category</th>
                <th>Severity</th>
                <th>Description</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {policies.map((p) => (
                <tr key={p.rule_id}>
                  <td className="mono" style={{ fontWeight: 700 }}>{p.rule_id}</td>
                  <td style={{ fontWeight: 600 }}>{p.name}</td>
                  <td>{formatCategoryLabel(p.category)}</td>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <SeverityBadge severity={p.severity} />
                      <select
                        className="select"
                        value={p.severity}
                        onChange={(e) => changeSeverity(p, e.target.value)}
                      >
                        <option value="LOW">LOW</option>
                        <option value="MEDIUM">MEDIUM</option>
                        <option value="HIGH">HIGH</option>
                        <option value="CRITICAL">CRITICAL</option>
                      </select>
                    </div>
                  </td>
                  <td style={{ fontSize: 12.5, maxWidth: 360 }}>{p.description}</td>
                  <td>
                    <button
                      type="button"
                      className={`btn btn-sm ${p.enabled ? "btn-primary" : ""}`}
                      onClick={() => togglePolicy(p)}
                    >
                      {p.enabled ? "Enabled" : "Disabled"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
