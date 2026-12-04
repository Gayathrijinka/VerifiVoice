import React, { useState } from "react";
import { api } from "../services/api";

export function IngestModal({ open, onClose, onIngested }) {
  const [mode, setMode] = useState("single");
  const [conversationId, setConversationId] = useState("");
  const [agentId, setAgentId] = useState("voice-bot-lending-01");
  const [agentName, setAgentName] = useState("Aria Lending Assistant");
  const [transcript, setTranscript] = useState(
    "Agent: Hello, I am an AI voice assistant calling on a recorded line. Could you verify your date of birth?\nCustomer: 1992-03-14.\nAgent: Thank you. Your account is in good standing."
  );
  const [csvFile, setCsvFile] = useState(null);
  const [batchJson, setBatchJson] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [resultMsg, setResultMsg] = useState("");

  if (!open) return null;

  const handleSubmitSingle = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    setResultMsg("");
    try {
      const payload = {
        conversation_id: conversationId.trim() || undefined,
        agent_id: agentId.trim(),
        agent_name: agentName.trim() || undefined,
        timestamp: new Date().toISOString(),
        transcript,
      };
      const res = await api.ingestConversation(payload);
      setResultMsg(
        `Audited ${res.conversation_id} -> Status: ${res.processing_status}, Risk: ${
          res.risk_level || "N/A"
        }${res.is_duplicate ? " (Duplicate returned idempotently)" : ""}`
      );
      onIngested();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleUploadCsv = async (e) => {
    e.preventDefault();
    if (!csvFile) {
      setError("Please select a .csv file first.");
      return;
    }
    setSubmitting(true);
    setError("");
    setResultMsg("");
    try {
      const res = await api.uploadCsv(csvFile);
      setResultMsg(
        `Batch ${res.job_id}: ${res.completed_count} completed, ${res.rejected_count} rejected, ${res.duplicate_count} duplicates.`
      );
      onIngested();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitBatchJson = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    setResultMsg("");
    try {
      const parsed = JSON.parse(batchJson);
      const list = Array.isArray(parsed) ? parsed : parsed.conversations;
      if (!Array.isArray(list)) {
        throw new Error("Expected a JSON array of conversation objects or { conversations: [...] }.");
      }
      const res = await api.ingestBatch(list, false);
      setResultMsg(
        `Batch ${res.job_id}: ${res.completed_count} completed, ${res.rejected_count} rejected, ${res.duplicate_count} duplicates.`
      );
      onIngested();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="card-header">
          <h2 className="card-title">Submit Voice Conversation(s) for Audit</h2>
          <button type="button" className="btn btn-sm" onClick={onClose}>
            Close
          </button>
        </div>

        <div style={{ display: "flex", gap: "8px", marginBottom: "14px" }}>
          <button
            type="button"
            className={`btn btn-sm ${mode === "single" ? "btn-primary" : ""}`}
            onClick={() => setMode("single")}
          >
            Single Transcript
          </button>
          <button
            type="button"
            className={`btn btn-sm ${mode === "json" ? "btn-primary" : ""}`}
            onClick={() => setMode("json")}
          >
            Batch JSON
          </button>
          <button
            type="button"
            className={`btn btn-sm ${mode === "csv" ? "btn-primary" : ""}`}
            onClick={() => setMode("csv")}
          >
            CSV Upload
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {resultMsg && <div className="alert alert-success">{resultMsg}</div>}

        {mode === "single" && (
          <form onSubmit={handleSubmitSingle} style={{ display: "grid", gap: "12px" }}>
            <div className="two-col-grid" style={{ marginBottom: 0 }}>
              <div className="filter-field">
                <label>Conversation ID (optional)</label>
                <input
                  className="input"
                  placeholder="Auto-generated if blank"
                  value={conversationId}
                  onChange={(e) => setConversationId(e.target.value)}
                />
              </div>
              <div className="filter-field">
                <label>Agent ID *</label>
                <input
                  className="input"
                  required
                  value={agentId}
                  onChange={(e) => setAgentId(e.target.value)}
                />
              </div>
            </div>

            <div className="filter-field">
              <label>Agent Name</label>
              <input
                className="input"
                value={agentName}
                onChange={(e) => setAgentName(e.target.value)}
              />
            </div>

            <div className="filter-field">
              <label>Transcript (Agent: ... / Customer: ...) *</label>
              <textarea
                className="textarea"
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
              />
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Auditing..." : "Run Safety & Invariant Audit"}
              </button>
            </div>
          </form>
        )}

        {mode === "json" && (
          <form onSubmit={handleSubmitBatchJson} style={{ display: "grid", gap: "12px" }}>
            <div className="filter-field">
              <label>JSON Array of Conversations</label>
              <textarea
                className="textarea mono"
                placeholder='[{"agent_id":"bot-1","timestamp":"2026-12-04T12:00:00Z","transcript":"Agent: ..."}]'
                value={batchJson}
                onChange={(e) => setBatchJson(e.target.value)}
              />
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Processing Batch..." : "Submit Batch JSON"}
              </button>
            </div>
          </form>
        )}

        {mode === "csv" && (
          <form onSubmit={handleUploadCsv} style={{ display: "grid", gap: "12px" }}>
            <p className="card-subtitle" style={{ margin: 0 }}>
              Expected CSV columns: <span className="mono">conversation_id, agent_id, agent_name, timestamp, transcript</span>
            </p>
            <input
              type="file"
              accept=".csv"
              className="input"
              onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
            />
            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Uploading..." : "Upload & Audit CSV"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
