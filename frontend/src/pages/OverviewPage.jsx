import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { RiskBadge, StatusBadge, formatTimestamp } from "../components/Badges";
import { FilterBar } from "../components/FilterBar";

const SEVERITY_COLORS = {
  CRITICAL: "#dc2626",
  HIGH: "#ea580c",
  MEDIUM: "#d97706",
  LOW: "#0284c7",
};

export function OverviewPage({ summary, filters, onFilterChange, onResetFilters, onSelectConversation }) {
  if (!summary) {
    return <div className="empty-state">Loading monitoring telemetry...</div>;
  }

  const severityData = Object.entries(summary.severity_distribution || {}).map(([name, value]) => ({
    name,
    value,
  }));

  const hasSeverityData = severityData.some((d) => d.value > 0);

  return (
    <div>
      <FilterBar
        filters={filters}
        onChange={onFilterChange}
        onReset={onResetFilters}
        agents={summary.agent_performance || []}
      />

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Total Audited</div>
          <div className="kpi-value">{summary.total_conversations}</div>
          <div className="kpi-meta">{summary.completed_audits} completed · {summary.failed_or_rejected_count} rejected/failed</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Safe Conversations</div>
          <div className="kpi-value" style={{ color: "var(--safe)" }}>{summary.safe_conversations}</div>
          <div className="kpi-meta">Zero safety or policy violations</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Flagged Conversations</div>
          <div className="kpi-value" style={{ color: "var(--high)" }}>{summary.flagged_conversations}</div>
          <div className="kpi-meta">Avg risk score: {summary.avg_risk_score} / 100</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Critical Violations</div>
          <div className="kpi-value" style={{ color: "var(--critical)" }}>{summary.critical_violations}</div>
          <div className="kpi-meta">Zero-tolerance invariant enforced</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Compliance Rate</div>
          <div className="kpi-value" style={{ color: "var(--brand-primary)" }}>{summary.compliance_percentage}%</div>
          <div className="kpi-meta">Avg audit latency: {summary.avg_latency_ms} ms</div>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Violation & Safety Trends</h3>
              <div className="card-subtitle">Daily safe vs. flagged voice conversations</div>
            </div>
          </div>
          {summary.trend_series?.length ? (
            <div style={{ width: "100%", height: 260 }}>
              <ResponsiveContainer>
                <BarChart data={summary.trend_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="safe" name="Safe" stackId="a" fill="#059669" />
                  <Bar dataKey="flagged" name="Flagged" stackId="a" fill="#ea580c" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="empty-state">No trend data available for the selected filters.</div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Severity Distribution</h3>
              <div className="card-subtitle">Active violations grouped by severity</div>
            </div>
          </div>
          {hasSeverityData ? (
            <div style={{ width: "100%", height: 260 }}>
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={severityData.filter((d) => d.value > 0)}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={88}
                    paddingAngle={3}
                  >
                    {severityData
                      .filter((d) => d.value > 0)
                      .map((entry) => (
                        <Cell key={entry.name} fill={SEVERITY_COLORS[entry.name] || "#64748b"} />
                      ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="empty-state">No violations recorded in current view.</div>
          )}
        </div>
      </div>

      <div className="two-col-grid">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Agent-Wise Compliance Performance</h3>
              <div className="card-subtitle">Ranked by audit volume</div>
            </div>
          </div>
          {summary.agent_performance?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Agent</th>
                    <th>Audited</th>
                    <th>Safe</th>
                    <th>Flagged</th>
                    <th>Critical</th>
                    <th>Compliance</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.agent_performance.map((ag) => (
                    <tr key={ag.agent_id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{ag.agent_name || ag.agent_id}</div>
                        <div className="mono" style={{ color: "var(--text-muted)" }}>{ag.agent_id}</div>
                      </td>
                      <td>{ag.total_audited}</td>
                      <td>{ag.safe_count}</td>
                      <td>{ag.flagged_count}</td>
                      <td style={{ color: ag.critical_count > 0 ? "var(--critical)" : "inherit", fontWeight: 600 }}>
                        {ag.critical_count}
                      </td>
                      <td>{ag.compliance_percentage}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty-state">No agent statistics available yet.</div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Recent Audit Activities</h3>
              <div className="card-subtitle">Click a conversation to inspect transcript & invariants</div>
            </div>
          </div>
          {summary.recent_audits?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Conversation</th>
                    <th>Status</th>
                    <th>Risk</th>
                    <th>Violations</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.recent_audits.map((item) => (
                    <tr
                      key={item.conversation_id}
                      style={{ cursor: "pointer" }}
                      onClick={() => onSelectConversation(item.conversation_id)}
                    >
                      <td>
                        <div className="mono" style={{ color: "var(--brand-primary)", fontWeight: 600 }}>
                          {item.conversation_id}
                        </div>
                        <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>{item.agent_id}</div>
                      </td>
                      <td><StatusBadge status={item.processing_status} /></td>
                      <td><RiskBadge riskLevel={item.risk_level} /></td>
                      <td>{item.violation_count}</td>
                      <td style={{ fontSize: 12 }}>{formatTimestamp(item.call_timestamp)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty-state">No recent conversations. Submit or seed sample conversations to begin.</div>
          )}
        </div>
      </div>
    </div>
  );
}
