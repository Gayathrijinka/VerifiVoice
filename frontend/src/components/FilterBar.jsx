import React from "react";

export function FilterBar({ filters, onChange, onReset, agents = [] }) {
  const update = (key, value) => onChange({ ...filters, [key]: value });

  return (
    <div className="filter-bar">
      <div className="filter-field">
        <label>Agent</label>
        <select
          className="select"
          value={filters.agent_id || ""}
          onChange={(e) => update("agent_id", e.target.value)}
        >
          <option value="">All Agents</option>
          {agents.map((ag) => (
            <option key={ag.agent_id} value={ag.agent_id}>
              {ag.agent_name ? `${ag.agent_name} (${ag.agent_id})` : ag.agent_id}
            </option>
          ))}
        </select>
      </div>

      <div className="filter-field">
        <label>Category</label>
        <select
          className="select"
          value={filters.category || ""}
          onChange={(e) => update("category", e.target.value)}
        >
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
        <select
          className="select"
          value={filters.severity || ""}
          onChange={(e) => update("severity", e.target.value)}
        >
          <option value="">All Severities</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="HIGH">HIGH</option>
          <option value="MEDIUM">MEDIUM</option>
          <option value="LOW">LOW</option>
        </select>
      </div>

      <div className="filter-field">
        <label>Status</label>
        <select
          className="select"
          value={filters.processing_status || ""}
          onChange={(e) => update("processing_status", e.target.value)}
        >
          <option value="">All Statuses</option>
          <option value="COMPLETED">COMPLETED</option>
          <option value="REJECTED_INVALID">REJECTED_INVALID</option>
          <option value="FAILED">FAILED</option>
          <option value="PENDING">PENDING</option>
        </select>
      </div>

      <div className="filter-field">
        <label>From Date</label>
        <input
          type="date"
          className="input"
          value={filters.start_date ? filters.start_date.slice(0, 10) : ""}
          onChange={(e) =>
            update("start_date", e.target.value ? `${e.target.value}T00:00:00Z` : "")
          }
        />
      </div>

      <div className="filter-field">
        <label>To Date</label>
        <input
          type="date"
          className="input"
          value={filters.end_date ? filters.end_date.slice(0, 10) : ""}
          onChange={(e) =>
            update("end_date", e.target.value ? `${e.target.value}T23:59:59Z` : "")
          }
        />
      </div>

      <button type="button" className="btn" onClick={onReset}>
        Reset
      </button>
    </div>
  );
}
