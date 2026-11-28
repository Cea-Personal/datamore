from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class Metric(BaseModel):
    label: str
    value: str
    detail: str
    tone: Literal["cyan", "violet", "green", "rose", "amber"]


class Activity(BaseModel):
    id: int
    title: str
    agent: str
    created_at: str
    environment: str
    status: Literal["success", "running", "review"]


class Workspace(BaseModel):
    id: str
    name: str
    region: str
    status: str
    utilization: int = Field(ge=0, le=100)


class Dashboard(BaseModel):
    organization: str
    user_name: str
    system_status: str
    metrics: list[Metric]
    activities: list[Activity]
    workspaces: list[Workspace]


class AgentCommand(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    mode: Literal["ai-native", "dual"] = "ai-native"
    context: str | None = None


class AgentResponse(BaseModel):
    task_id: str
    status: Literal["planning", "requires_approval"]
    title: str
    summary: str
    steps: list[str]
    agent: str
    created_at: datetime


class ModeUpdate(BaseModel):
    mode: Literal["ai-native", "dual"]


class Resource(BaseModel):
    id: str
    kind: str
    name: str
    status: str
    region: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ResourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    region: str = Field(default="US-EAST-1", min_length=2, max_length=60)
    status: str = Field(default="provisioning", min_length=2, max_length=40)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    region: str | None = None
    status: str | None = None
    metadata: dict[str, Any] | None = None


class ActionResponse(BaseModel):
    resource: Resource
    action: str
    message: str


class SettingsUpdate(BaseModel):
    values: dict[str, bool | str | int | float]


class TaskDecision(BaseModel):
    approved: bool
