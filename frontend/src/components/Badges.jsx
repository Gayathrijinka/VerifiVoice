import React from "react";

export function RiskBadge({ riskLevel }) {
  if (!riskLevel) {
    return <span className="badge badge-neutral">N/A</span>;
  }
  const map = {
    Safe: "badge-safe",
    "Low Risk": "badge-low",
    "Medium Risk": "badge-medium",
    "High Risk": "badge-high",
    "Critical Risk": "badge-critical",
  };
  return <span className={`badge ${map[riskLevel] || "badge-neutral"}`}>{riskLevel}</span>;
}

export function SeverityBadge({ severity }) {
  const map = {
    LOW: "badge-low",
    MEDIUM: "badge-medium",
    HIGH: "badge-high",
    CRITICAL: "badge-critical",
  };
  return <span className={`badge ${map[severity] || "badge-neutral"}`}>{severity}</span>;
}

export function StatusBadge({ status }) {
  const map = {
    COMPLETED: "badge-safe",
    PROCESSING: "badge-low",
    PENDING: "badge-neutral",
    REJECTED_INVALID: "badge-medium",
    FAILED: "badge-critical",
  };
  return <span className={`badge ${map[status] || "badge-neutral"}`}>{status}</span>;
}

export function formatCategoryLabel(category) {
  if (!category) return "Unknown";
  return category
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function formatTimestamp(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
