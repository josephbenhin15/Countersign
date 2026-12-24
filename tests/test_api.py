from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_demo_and_reconciliation():
    demo = client.get("/demo/scenario").json()
    txid = demo["transaction_id"]
    result = client.post(f"/reconcile/{txid}").json()
    assert result["outcome"] == "LEDGER_CREDIT_MISSING"
    assert result["recommended_action"] == "REQUEST_HUMAN_APPROVAL"
