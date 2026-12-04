import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../services/api";
import { formatCategoryLabel } from "../components/Badges";

export function AnalyticsPage({ summary }) {
  if (!summary) return <div className="empty-state">Loading analytics...</div>;

  const categoryData = (summary.category_distribution || []).map((c) => ({
    name: formatCategoryLabel(c.category),
    count: c.count,
  }));

  const riskData = Object.entries(summary.risk_distribution || {}).map(([name, count]) => ({
    name,
    count,
  }));

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">Compliance & Violation Reports</h3>
            <div className="card-subtitle">Download complete CSV audit trails or inspect category/risk breakdowns</div>
          </div>
          <a className="btn btn-primary" href={api.getCsvDownloadUrl()} download>
            Download Audits CSV
          </a>
        </div>
      </div>

      <div className="two-col-grid">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Violations by Policy Category</h3>
          </div>
          {categoryData.length ? (
            <div style={{ width: "100%", height: 280 }}>
              <ResponsiveContainer>
                <BarChart data={categoryData} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="name" width={145} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Violations" fill="#1d4ed8" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="empty-state">No category violations recorded yet.</div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Risk Tier Distribution</h3>
          </div>
          <div style={{ width: "100%", height: 280 }}>
            <ResponsiveContainer>
              <BarChart data={riskData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" name="Conversations" fill="#0f172a" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
