# SLOM Metric Proposals - Define + Implement Workflow

## Overview

This feature enables a two-phase workflow for managing metrics:
1. **Define** - Business users create logical metric proposals with business context
2. **Implement** - Analysts bind proposals to physical UC Metric Views

## Data Model

### Delta Tables (in `users.slom`)

| Table | Purpose |
|-------|---------|
| `metric_proposals` | Logical metric definitions (system of record) |
| `metric_view_proposals` | Optional: proposed new metric view specs |
| `metric_bindings` | Links logical proposals to physical UC artifacts |
| `metric_reconciliation_events` | Audit trail for all binding events |

## Workflow States

### Proposal Status
- `DRAFT` - Initial state, editable by owner
- `SUBMITTED` - Sent for analyst review
- `NEEDS_INFO` - Analyst requests more information
- `ACCEPTED` - Analyst approves feasibility
- `REJECTED` - Analyst rejects proposal
- `IMPLEMENTED` - Bound to physical UC Metric View

### Binding Status
- `UNBOUND` - No physical binding yet
- `BOUND_PENDING_HARVEST` - Binding set, awaiting harvest confirmation
- `BOUND_CONFIRMED` - Physical measure exists in harvested data

## API Endpoints

### Business User Endpoints
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/proposals` | Create new proposal |
| GET | `/api/proposals` | List proposals (filter: `?mine=true&status=`) |
| GET | `/api/proposals/{id}` | Get proposal details |
| PATCH | `/api/proposals/{id}` | Update draft proposal |
| POST | `/api/proposals/{id}/submit` | Submit for review |
| POST | `/api/proposals/{id}/view-proposal` | Add proposed view spec |

### Analyst Endpoints
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/proposals/{id}/review` | Review (ACCEPTED/NEEDS_INFO/REJECTED) |
| POST | `/api/proposals/{id}/bind` | Bind to UC Metric View + measure |

### Merged View
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/proposals/{id}/resolved` | Get merged logical + physical view |

### Reconciliation
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/proposals/reconcile` | Run reconciliation (match bindings to harvested) |
| GET | `/api/proposals/reconciliation-events` | Get audit events |

## Setup

### 1. Create Tables
Run the DDL notebook to create the proposals tables:

```bash
# Via Databricks CLI
databricks bundle run slom_proposals_setup

# Or run notebook directly
databricks workspace export-run ./notebooks/proposals_ddl.py
```

### 2. Deploy App
```bash
databricks bundle deploy
databricks apps deploy slom-registry --source-code-path /Workspace/Users/YOUR_EMAIL/.bundle/slom-registry/dev/files
```

## Reconciliation

Reconciliation runs automatically after each harvest (in `metric_harvester_v2.py`).

To run manually:
```bash
# Via API
curl -X POST https://your-app.databricksapps.com/api/proposals/reconcile
```

What reconciliation does:
1. Finds all bindings with status `UNBOUND` or `BOUND_PENDING_HARVEST`
2. Checks if the bound measure exists in harvested `slom.metrics` table
3. If found: Updates binding to `BOUND_CONFIRMED`, proposal to `IMPLEMENTED`
4. Logs event to `metric_reconciliation_events`

## UI Features

### Metric Proposals Page
- Create new proposals with wizard
- Filter by status and ownership
- View proposal details with timeline

### Create Metric Wizard
1. **Step 1**: Define logical metric (name, definition, purpose, dimensions)
2. **Step 2**: Choose implementation path:
   - Attach to existing UC Metric View
   - Propose new view (source, joins, expression)
   - Decide later
3. **Step 3**: Review and create

### Proposal Detail Page
- View business definition
- Analyst review panel (Accept/Reject/Need Info)
- Bind to physical UC artifact
- View physical implementation when bound
- Timeline of events

## Permissions

| Role | Capabilities |
|------|--------------|
| Viewer | View proposals |
| Analyst | Review, bind proposals |
| Steward | Review, bind, certify |
| Admin | All + manage users |

## Best Practices

1. **Business users** should provide complete definitions before submitting
2. **Analysts** should verify feasibility before accepting
3. **Bindings** should match measure names exactly
4. Run **reconciliation** after each harvest to update statuses
5. Use **expected dimensions** to help analysts understand requirements
