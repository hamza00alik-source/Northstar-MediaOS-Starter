from fastapi.testclient import TestClient

from mediaos import api
from mediaos.repository import Repository


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "business.sqlite3"))
    return TestClient(api.app)


def test_crm_lead_pipeline_and_customer_conversion(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    lead = client.post("/business/leads", json={
        "company_name": "Example Importer",
        "contact_name": "Buyer",
        "country": "Germany",
        "need": "Private-label baby clothing",
        "estimated_value": "2500",
        "currency": "USD",
    })
    assert lead.status_code == 200
    lead_id = lead.json()["id"]

    qualified = client.patch(f"/business/leads/{lead_id}/stage", json={
        "stage": "qualified", "note": "Requirements confirmed"
    })
    assert qualified.status_code == 200
    assert qualified.json()["stage"] == "qualified"

    proposal = client.patch(f"/business/leads/{lead_id}/stage", json={"stage": "proposal"})
    assert proposal.status_code == 200
    negotiation = client.patch(f"/business/leads/{lead_id}/stage", json={"stage": "negotiation"})
    assert negotiation.status_code == 200
    won = client.patch(f"/business/leads/{lead_id}/stage", json={"stage": "won"})
    assert won.status_code == 200

    customer = client.post(f"/business/leads/{lead_id}/convert")
    assert customer.status_code == 200
    assert customer.json()["company_name"] == "Example Importer"
    assert client.post(f"/business/leads/{lead_id}/convert").json()["id"] == customer.json()["id"]
    assert len(client.get("/business/events").json()) >= 5


def test_lead_pipeline_rejects_invalid_stage_transition(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    lead = client.post("/business/leads", json={"company_name": "New Prospect"}).json()
    response = client.patch(f"/business/leads/{lead['id']}/stage", json={"stage": "won"})
    assert response.status_code == 409


def test_business_tasks_require_valid_relationships(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/business/tasks", json={
        "title": "Follow up with buyer",
        "related_lead_id": "00000000-0000-0000-0000-000000000001",
    })
    assert response.status_code == 404

    lead = client.post("/business/leads", json={"company_name": "Buyer Co"}).json()
    task = client.post("/business/tasks", json={
        "title": "Confirm specifications",
        "priority": 1,
        "related_lead_id": lead["id"],
    })
    assert task.status_code == 200
    assert client.get("/business/tasks?status=open").json()[0]["title"] == "Confirm specifications"


def test_quote_and_invoice_are_drafts_only(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    customer = client.post("/business/customers", json={
        "company_name": "Customer Ltd", "country": "UAE"
    }).json()
    quote = client.post("/business/quotes", json={
        "customer_id": customer["id"],
        "currency": "USD",
        "lines": [
            {"description": "Sourcing service", "quantity": "1", "unit_price": "250"}
        ],
    })
    assert quote.status_code == 200
    assert quote.json()["status"] == "draft"
    assert "Not approved" in quote.json()["approval_note"]

    invoice = client.post("/business/invoices", json={
        "customer_id": customer["id"],
        "quote_id": quote.json()["id"],
        "currency": "USD",
        "lines": [
            {"description": "Sourcing service", "quantity": "1", "unit_price": "250"}
        ],
    })
    assert invoice.status_code == 200
    assert invoice.json()["status"] == "draft"
    assert "Not issued" in invoice.json()["approval_note"]


def test_quote_cannot_be_created_for_unknown_customer(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/business/quotes", json={
        "customer_id": "00000000-0000-0000-0000-000000000001",
        "lines": [{"description": "Service", "quantity": 1, "unit_price": 10}],
    })
    assert response.status_code == 404
