import React, { useEffect, useState } from "react";
import { api } from "../services/api";

export function SettingsPage() {
  const [settings, setSettings] = useState(null);

  useEffect(() => {
    api.getSettings().then(setSettings).catch(() => setSettings(null));
  }, []);

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Runtime Engine Settings</h3>
        </div>
        {settings ? (
          <div className="table-wrap">
            <table>
              <tbody>
                <tr><th>Application</th><td>{settings.app_name} v{settings.app_version} ({settings.app_env})</td></tr>
                <tr><th>Database Dialect</th><td className="mono">{settings.database_dialect}</td></tr>
                <tr><th>Batch Chunk Size</th><td className="mono">{settings.batch_size} records/commit</td></tr>
                <tr><th>Max Batch Limit</th><td className="mono">{settings.max_batch_records} records</td></tr>
                <tr><th>Max Transcript Length</th><td className="mono">{settings.max_transcript_chars} chars</td></tr>
                <tr><th>Calibrated NLP Fallback</th><td className="mono">{String(settings.enable_ml_classifier)}</td></tr>
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty-state">Unable to load runtime settings.</div>
        )}
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Risk Scoring Methodology & Invariant Guarantees</h3>
        </div>
        <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginTop: 0 }}>
          Risk scores aggregate violation weights (LOW=10, MEDIUM=22, HIGH=45, CRITICAL=80) with a 0.7x diminishing factor per repeat hit within the same tier, capped at 100. Hard safety floors ensure any CRITICAL violation forces Critical Risk (score ≥ 85) and any HIGH violation forces at least High Risk (score ≥ 55).
        </p>
        <p style={{ fontSize: 13.5, color: "var(--text-secondary)", marginBottom: 0 }}>
          Deterministic rule hits never emit synthetic confidence probabilities. Only Platt-calibrated TF-IDF + Logistic Regression predictions include calibrated probability scores.
        </p>
      </div>
    </div>
  );
}
