# Stackforge

An AI-native control plane for building and operating data platforms. The frontend is a Next.js TypeScript application and the backend is a FastAPI service.

## Structure

- `apps/web` — Next.js frontend and backend-for-frontend API routes
- `apps/api` — FastAPI agent control-plane API
- `stackforge_designs` — visual reference images

## Local development

Install the frontend dependencies:

```bash
npm install
```

Create a Python environment and install the API:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r apps/api/requirements.txt
```

Run both services in separate terminals:

```bash
npm run api
npm run dev
```

The web application runs at `http://localhost:3000`, the API at `http://localhost:8000`, and OpenAPI documentation at `http://localhost:8000/docs`.

Stackforge stores local state in `apps/api/stackforge.db`. Set `STACKFORGE_DB_PATH` to use a different SQLite database. Docker Compose mounts the API database in the `stackforge_data` volume.

## Functional control plane

The interface is connected to the FastAPI service through the Next.js `/api/control/*` proxy. It supports persistent create, update, action, and delete workflows for workspaces, data sources, data sinks, pipelines, alerts, environments, and connectors. Agent commands create tracked tasks and require explicit approval for production or destructive operations. Settings, activity history, quality scans, dashboard metrics, deployment-style resource actions, and AI-native/dual mode switching are also persisted through the API.

The main API groups are:

- `/api/v1/resources/{kind}` — resource CRUD
- `/api/v1/resources/{kind}/{id}/actions/{action}` — lifecycle operations
- `/api/v1/agent/commands` and `/api/v1/agent/tasks/{id}/decision` — agent planning and approval
- `/api/v1/dashboard`, `/api/v1/activities`, `/api/v1/settings`, and `/api/v1/quality/scans`

Run verification with:

```bash
PYTHONPATH=apps/api python3 -m pytest apps/api/tests -q
npm run build --workspace=@stackforge/web
```

## Design routes

The organization overview is available at `/`. Faithful implementations of the supplied valid image references are available under `/designs/[screen]`, including:

- `/designs/ai-command-center`
- `/designs/workspaces` and `/designs/create-workspace`
- `/designs/workspace-overview`
- `/designs/pipelines`, `/designs/pipeline-detail`, and `/designs/pipeline-builder`
- `/designs/pipeline-promotion` and `/designs/pipeline-insights`
- `/designs/data-sources`, `/designs/data-sinks`, and `/designs/configure-sink`
- `/designs/repository`, `/designs/catalog`, and `/designs/data-contract`
- `/designs/quality`, `/designs/monitoring`, and `/designs/observability`
- `/designs/environments` and `/designs/mcp`
- `/designs/deployments` and `/designs/tools`
- `/designs/alerts` and `/designs/workspace-alerts`
- `/designs/documentation` and `/designs/contract-guide`
- `/designs/settings-privacy` and `/designs/settings-customization`
- `/designs/settings-agent`, `/designs/settings-access`, and `/designs/settings-mode`

Every main-sidebar destination is a production route. Architecture opens the visual pipeline builder; catalog assets have a detail and lineage flow; deployments and open-source tools expose persistent lifecycle actions; and the settings tabs persist agent, access, privacy, theme, and operational-mode choices.

Some files named `screen.png` in `stackforge_designs` contain the text `Image failed to fetch` instead of PNG image data. Those placeholders were not reconstructed from the accompanying HTML.

For a containerized environment, run `docker compose up --build`.
