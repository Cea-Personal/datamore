from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from . import database
from .models import (
    ActionResponse, Activity, AgentCommand, AgentResponse, Dashboard, Metric, ModeUpdate,
    Resource, ResourceCreate, ResourceUpdate, SettingsUpdate, TaskDecision, Workspace,
)

RESOURCE_KINDS = {"workspaces", "sources", "sinks", "pipelines", "alerts", "environments", "connectors", "deployments", "tools"}
ACTION_STATUS = {
    "start": "running", "run": "running", "rerun": "running", "resume": "running",
    "pause": "paused", "stop": "stopped", "validate": "connected", "reconnect": "connected",
    "sync": "syncing", "resolve": "resolved", "promote": "promoting", "rollback": "rolling_back",
    "deploy": "deploying", "redeploy": "deploying", "install": "installed", "uninstall": "available", "scan": "scanning",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.initialize()
    yield


app = FastAPI(title="Stackforge API", version="0.2.0", description="Persistent agent control plane for the Stackforge data platform.", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
database.initialize()


def ensure_kind(kind: str) -> None:
    if kind not in RESOURCE_KINDS:
        raise HTTPException(404, f"Unknown resource kind: {kind}")


@app.get("/api/v1/health")
async def health() -> dict[str, str]:
    return {"status": "healthy", "service": "stackforge-api", "version": "0.2.0"}


@app.get("/api/v1/dashboard", response_model=Dashboard)
async def dashboard() -> Dashboard:
    workspaces = database.list_resources("workspaces")
    pipelines = database.list_resources("pipelines")
    tasks = database.list_activities(200)
    activities = database.list_activities(4)
    return Dashboard(
        organization="NovaCore Systems", user_name="Michael", system_status="Operational",
        metrics=[
            Metric(label="Active pipelines", value=str(sum(item["status"] in {"running", "stable"} for item in pipelines)), detail=f"{sum(item['status'] == 'running' for item in pipelines)} running now", tone="cyan"),
            Metric(label="Data processed", value="1.8 TB", detail="+12.4% this week", tone="violet"),
            Metric(label="System health", value="99.98%", detail="All systems nominal", tone="green"),
            Metric(label="AI tasks", value=str(len(tasks)), detail="Automations recorded", tone="rose"),
        ],
        activities=[Activity(id=item["id"], title=item["title"], agent=item["agent"], created_at=item["created_at"], environment=item["environment"], status=item["status"]) for item in activities],
        workspaces=[Workspace(id=item["id"], name=item["name"], region=item["region"], status=item["status"], utilization=int(item["metadata"].get("utilization", 0))) for item in workspaces],
    )


@app.get("/api/v1/resources/{kind}", response_model=list[Resource])
async def resources(kind: str) -> list[dict]:
    ensure_kind(kind)
    return database.list_resources(kind)


@app.post("/api/v1/resources/{kind}", response_model=Resource, status_code=201)
async def create_resource(kind: str, payload: ResourceCreate) -> dict:
    ensure_kind(kind)
    return database.create_resource(kind, payload.name, payload.region, payload.status, payload.metadata)


@app.get("/api/v1/resources/{kind}/{resource_id}", response_model=Resource)
async def resource(kind: str, resource_id: str) -> dict:
    ensure_kind(kind)
    item = database.get_resource(kind, resource_id)
    if not item:
        raise HTTPException(404, "Resource not found")
    return item


@app.patch("/api/v1/resources/{kind}/{resource_id}", response_model=Resource)
async def patch_resource(kind: str, resource_id: str, payload: ResourceUpdate) -> dict:
    ensure_kind(kind)
    item = database.update_resource(kind, resource_id, payload.model_dump(exclude_unset=True))
    if not item:
        raise HTTPException(404, "Resource not found")
    database.add_activity(f"{item['name']} configuration updated", f"{kind.title()} agent", item["region"], "success")
    return item


@app.delete("/api/v1/resources/{kind}/{resource_id}", status_code=204)
async def remove_resource(kind: str, resource_id: str) -> Response:
    ensure_kind(kind)
    item = database.get_resource(kind, resource_id)
    if not item:
        raise HTTPException(404, "Resource not found")
    if not database.delete_resource(kind, resource_id):
        raise HTTPException(404, "Resource not found")
    database.add_activity(f"{item['name']} removed", f"{kind.title()} agent", item["region"], "review")
    return Response(status_code=204)


@app.post("/api/v1/resources/{kind}/{resource_id}/actions/{action}", response_model=ActionResponse, status_code=202)
async def resource_action(kind: str, resource_id: str, action: str) -> ActionResponse:
    ensure_kind(kind)
    if action not in ACTION_STATUS:
        raise HTTPException(400, f"Unsupported action: {action}")
    current = database.get_resource(kind, resource_id)
    if not current:
        raise HTTPException(404, "Resource not found")
    updated = database.update_resource(kind, resource_id, {"status": ACTION_STATUS[action]})
    database.add_activity(f"{action.title()} requested for {current['name']}", f"{kind.title()} agent", current["region"], "running")
    return ActionResponse(resource=Resource.model_validate(updated), action=action, message=f"{action.title()} accepted for {current['name']}")


@app.get("/api/v1/activities")
async def activities(limit: int = Query(default=20, ge=1, le=100)) -> list[dict]:
    return database.list_activities(limit)


@app.get("/api/v1/settings")
async def settings() -> dict:
    return database.get_settings()


@app.put("/api/v1/settings")
async def update_settings(payload: SettingsUpdate) -> dict:
    database.add_activity("Organization settings updated", "Governance agent", "Global", "success")
    return database.save_settings(payload.values)


@app.put("/api/v1/preferences/mode")
async def update_mode(update: ModeUpdate) -> dict[str, str]:
    database.save_settings({"mode": update.mode})
    return {"mode": update.mode, "status": "saved"}


@app.post("/api/v1/quality/scans", status_code=202)
async def run_quality_scan() -> dict[str, str]:
    scan_id = f"scan_{uuid4().hex[:10]}"
    database.add_activity("Full data quality scan started", "Quality agent", "Production", "running")
    return {"id": scan_id, "status": "running", "message": "Quality scan accepted"}


@app.post("/api/v1/agent/commands", response_model=AgentResponse, status_code=202)
async def create_agent_command(command: AgentCommand) -> AgentResponse:
    requires_approval = any(word in command.prompt.lower() for word in ("deploy", "delete", "production", "scale", "rollback"))
    task_id = f"task_{uuid4().hex[:10]}"
    status = "requires_approval" if requires_approval else "planning"
    steps = ["Inspect the current platform state", "Draft the required configuration", "Validate dependencies and policies", "Present changes for approval"]
    summary = f'I analyzed your request: “{command.prompt}”'
    database.create_task(task_id, command.prompt, command.mode, status, summary, steps)
    database.add_activity(f"Agent task created: {command.prompt[:70]}", "Orchestrator agent", command.context or "Global", "running")
    return AgentResponse(task_id=task_id, status=status, title="Stackforger has prepared a plan", summary=summary, steps=steps, agent="Orchestrator agent", created_at=datetime.now(UTC))


@app.post("/api/v1/agent/tasks/{task_id}/decision", status_code=202)
async def decide_agent_task(task_id: str, decision: TaskDecision) -> dict:
    task = database.update_task(task_id, "approved" if decision.approved else "rejected")
    if not task:
        raise HTTPException(404, "Agent task not found")
    database.add_activity(f"Agent task {'approved' if decision.approved else 'rejected'}", "Orchestrator agent", "Global", "running" if decision.approved else "review")
    return {"task_id": task_id, "status": task["status"]}
