from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_dashboard() -> None:
    response = client.get("/api/v1/dashboard")
    assert response.status_code == 200
    assert len(response.json()["metrics"]) == 4


def test_agent_command_requires_approval_for_deployments() -> None:
    response = client.post("/api/v1/agent/commands", json={"prompt": "Deploy the pipeline to production", "mode": "ai-native"})
    assert response.status_code == 202
    assert response.json()["status"] == "requires_approval"


def test_resource_crud_and_action() -> None:
    created = client.post("/api/v1/resources/workspaces", json={"name": "Test Workspace", "region": "EU-WEST-1", "metadata": {"utilization": 10}})
    assert created.status_code == 201
    resource_id = created.json()["id"]

    dashboard = client.get("/api/v1/dashboard")
    assert dashboard.status_code == 200
    assert any(workspace["id"] == resource_id for workspace in dashboard.json()["workspaces"])

    action = client.post(f"/api/v1/resources/workspaces/{resource_id}/actions/start")
    assert action.status_code == 202
    assert action.json()["resource"]["status"] == "running"

    deleted = client.delete(f"/api/v1/resources/workspaces/{resource_id}")
    assert deleted.status_code == 204


def test_settings_and_quality_scan() -> None:
    settings = client.put("/api/v1/settings", json={"values": {"retention_active": False}})
    assert settings.status_code == 200
    assert settings.json()["retention_active"] is False

    scan = client.post("/api/v1/quality/scans")
    assert scan.status_code == 202


def test_deployment_and_tool_lifecycle() -> None:
    deployments = client.get("/api/v1/resources/deployments")
    tools = client.get("/api/v1/resources/tools")
    assert deployments.status_code == 200
    assert tools.status_code == 200
    assert deployments.json()
    assert tools.json()

    deployment_id = deployments.json()[0]["id"]
    redeploy = client.post(f"/api/v1/resources/deployments/{deployment_id}/actions/redeploy")
    assert redeploy.status_code == 202
    assert redeploy.json()["resource"]["status"] == "deploying"

    tool_id = tools.json()[0]["id"]
    install = client.post(f"/api/v1/resources/tools/{tool_id}/actions/install")
    assert install.status_code == 202
    assert install.json()["resource"]["status"] == "installed"
