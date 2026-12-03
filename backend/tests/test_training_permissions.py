from app.routers import models
from tests.conftest import login


def test_training_requires_admin_and_carries_requester_identity(client, monkeypatch):
    observed = []
    def service(method, path, payload=None, *, training=False):
        observed.append((method, path, payload, training))
        return {"status": "queued"}
    monkeypatch.setattr(models, "request_home_credit", service)

    def auth(email, password):
        return {"Authorization": f"Bearer {login(client, email, password)}"}
    worker = auth("officer@test.com", "Officer@123456")
    admin = auth("admin@test.com", "Admin@123456")
    endpoint = "/api/models/training"
    assert client.get(endpoint, headers=worker).status_code == 403
    assert client.post(endpoint, headers=worker).status_code == 403
    assert client.post(endpoint + "/activate/old", headers=worker).status_code == 403
    assert observed == []
    assert client.post(endpoint, headers=admin).status_code == 202
    method, path, requester, authenticated = observed[0]
    assert (method, path, requester["requester_name"], authenticated) == ("POST", "/training", "Admin Test", True)
    assert requester["requested_by"] > 0
