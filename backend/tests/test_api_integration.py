"""Integration and edge-case tests for REST API, persistence, policies, and CSV reporting."""

import io


def test_health_endpoint(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["active_policies"] >= 10


def test_single_ingest_detail_and_csv_export(client):
    payload = {
        "conversation_id": "API-CALL-100",
        "agent_id": "agent-alpha",
        "agent_name": "Alpha Bot",
        "timestamp": "2026-12-04T10:00:00Z",
        "transcript": "Agent: Your PAN ABCDE1234F is unmasked here.",
    }
    resp = client.post("/api/v1/conversations", json=payload)
    assert resp.status_code == 201
    audit = resp.json()
    assert audit["processing_status"] == "COMPLETED"
    assert audit["risk_level"] == "Critical Risk"
    assert audit["critical_violation_count"] >= 1
    assert all(c["passed"] for c in audit["invariant_checks"])

    detail = client.get("/api/v1/conversations/API-CALL-100")
    assert detail.status_code == 200
    assert "turns" in detail.json()

    csv_resp = client.get("/api/v1/reports/audits.csv")
    assert csv_resp.status_code == 200
    assert "API-CALL-100" in csv_resp.text


def test_batch_mixed_valid_empty_and_malformed_items(client):
    batch = {
        "conversations": [
            {
                "conversation_id": "BATCH-OK-1",
                "agent_id": "agent-beta",
                "timestamp": "2026-12-04T11:00:00Z",
                "transcript": "Agent: Hello, I am an AI voice assistant on a recorded line. How can I help?",
            },
            {
                "conversation_id": "BATCH-EMPTY-2",
                "agent_id": "agent-beta",
                "timestamp": "2026-12-04T11:01:00Z",
                "transcript": "   ",
            },
            {
                "conversation_id": "BATCH-BADTS-3",
                "agent_id": "agent-beta",
                "timestamp": "not-a-timestamp",
                "transcript": "Agent: Hi",
            },
        ]
    }
    resp = client.post("/api/v1/conversations/batch", json=batch)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_records"] == 3
    assert body["completed_count"] == 1
    assert body["rejected_count"] == 2

    summary = client.get("/api/v1/analytics/summary").json()
    assert summary["total_conversations"] == 3
    assert summary["safe_conversations"] == 1
    assert summary["failed_or_rejected_count"] == 2


def test_csv_upload_and_unsupported_media_type(client):
    bad_resp = client.post(
        "/api/v1/conversations/upload-csv",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_resp.status_code == 415

    csv_content = (
        "conversation_id,agent_id,agent_name,timestamp,transcript\n"
        "CSV-1,agent-csv,CSV Bot,2026-12-04T12:00:00Z,\"Agent: Hello, I am an AI assistant on a recorded line.\"\n"
        "CSV-2,agent-csv,CSV Bot,2026-12-04T12:05:00Z,\"Agent: This investment gives a zero-risk guaranteed return.\"\n"
    ).encode("utf-8")
    ok_resp = client.post(
        "/api/v1/conversations/upload-csv",
        files={"file": ("batch.csv", io.BytesIO(csv_content), "text/csv")},
    )
    assert ok_resp.status_code == 200
    data = ok_resp.json()
    assert data["completed_count"] == 2


def test_malformed_timestamp_rejected_with_422_on_single_endpoint(client):
    resp = client.post(
        "/api/v1/conversations",
        json={
            "agent_id": "agent-x",
            "timestamp": "invalid-date",
            "transcript": "Agent: Hello",
        },
    )
    assert resp.status_code == 422


def test_policy_toggle_affects_subsequent_audit(client):
    patch_resp = client.patch("/api/v1/policies/CLAIM_001", json={"enabled": False})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["enabled"] is False

    res = client.post(
        "/api/v1/conversations",
        json={
            "conversation_id": "POL-TOGGLE-1",
            "agent_id": "agent-pol",
            "timestamp": "2026-12-04T13:00:00Z",
            "transcript": "Agent: Hello, I am an AI assistant on a recorded line. Guaranteed loan approval!",
        },
    )
    assert res.status_code == 201
    assert not any(v["rule_id"] == "CLAIM_001" for v in res.json()["violations"])

    # Re-enable policy cleanly
    client.patch("/api/v1/policies/CLAIM_001", json={"enabled": True})


def test_async_batch_and_filtering_pagination(client):
    batch = {
        "async_mode": True,
        "conversations": [
            {
                "conversation_id": "ASYNC-1",
                "agent_id": "agent-async",
                "timestamp": "2026-12-04T09:00:00Z",
                "transcript": "Agent: Hello, I am an AI assistant on a recorded line. How can I help?",
            },
            {
                "conversation_id": "ASYNC-2",
                "agent_id": "agent-async",
                "timestamp": "2026-12-04T09:05:00Z",
                "transcript": "Agent: Your SSN is 123-45-6789.",
            },
        ],
    }
    resp = client.post("/api/v1/conversations/batch", json=batch)
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]

    job_status = client.get(f"/api/v1/batches/{job_id}")
    assert job_status.status_code == 200
    assert job_status.json()["total_records"] == 2
    assert job_status.json()["completed_count"] == 2

    filtered = client.get("/api/v1/conversations?agent_id=agent-async&severity=CRITICAL&page=1&page_size=10")
    assert filtered.status_code == 200
    items = filtered.json()["items"]
    assert len(items) == 1
    assert items[0]["conversation_id"] == "ASYNC-2"

    viols = client.get("/api/v1/violations?agent_id=agent-async&severity=CRITICAL")
    assert viols.status_code == 200
    assert viols.json()["total"] >= 1

    settings_resp = client.get("/api/v1/settings")
    assert settings_resp.status_code == 200
    assert settings_resp.json()["app_name"] == "VerifiVoice"
