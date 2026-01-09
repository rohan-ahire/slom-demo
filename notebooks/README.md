# SLOM Metric Harvester

A Databricks notebook that harvests Unity Catalog Metric Views, extracts their YAML definitions, and stores them in Delta tables for the SLOM Registry application.

## Overview

The Metric Harvester performs the following operations:

1. **Scans Unity Catalog** for views matching the configured catalog/schema allowlist
2. **Identifies Metric Views** by detecting `WITH METRICS` + `LANGUAGE YAML` in the view DDL
3. **Extracts YAML definitions** from between `$$` delimiters
4. **Computes content hashes** (SHA256) for change detection
5. **Upserts to Delta tables** with version history tracking
6. **Records audit logs** for observability

## Architecture

```
┌─────────────────────────┐
│   Unity Catalog         │
│  ┌──────────────────┐   │
│  │ Metric Views     │   │
│  │ (WITH METRICS    │   │
│  │  LANGUAGE YAML)  │   │
│  └──────────────────┘   │
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│   Metric Harvester      │
│   (This Notebook)       │
│  ┌──────────────────┐   │
│  │ • Scan catalogs  │   │
│  │ • Extract YAML   │   │
│  │ • Compute hash   │   │
│  │ • Detect changes │   │
│  └──────────────────┘   │
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│   Delta Tables          │
│  ┌──────────────────┐   │
│  │ metric_registry  │◄──┼── Latest state per metric
│  ├──────────────────┤   │
│  │ metric_versions  │◄──┼── Version history (append-only)
│  ├──────────────────┤   │
│  │ harvest_runs     │◄──┼── Audit logs
│  └──────────────────┘   │
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│   Lakebase / SLOM App   │
│   (Fast reads for UI)   │
└─────────────────────────┘
```

## Delta Table Schemas

### `slom.metric_registry` (Latest Snapshot)

| Column | Type | Description |
|--------|------|-------------|
| `metric_id` | STRING | Stable ID: `catalog.schema.view_name` |
| `catalog_name` | STRING | Unity Catalog name |
| `schema_name` | STRING | Schema name |
| `view_name` | STRING | View name |
| `full_name` | STRING | Fully qualified name |
| `is_metric_view` | BOOLEAN | True if contains `WITH METRICS` + `LANGUAGE YAML` |
| `yaml_definition` | STRING | Extracted YAML only |
| `ddl_text` | STRING | Full CREATE VIEW DDL |
| `definition_hash` | STRING | SHA256 of yaml_definition |
| `yaml_spec_version` | STRING | Parsed `version:` field from YAML |
| `lifecycle_status` | STRING | `draft` \| `certified` \| `deprecated` (app-managed) |
| `owner` | STRING | Metric owner (app-managed) |
| `steward` | STRING | Data steward (app-managed) |
| `certified_at` | TIMESTAMP | When certified |
| `deprecated_at` | TIMESTAMP | When deprecated |
| `last_harvested_at` | TIMESTAMP | Last seen by harvester |
| `created_at` | TIMESTAMP | First discovered |
| `updated_at` | TIMESTAMP | Definition last changed |

### `slom.metric_versions` (Version History)

| Column | Type | Description |
|--------|------|-------------|
| `metric_id` | STRING | Stable ID |
| `definition_hash` | STRING | SHA256 of this version |
| `yaml_definition` | STRING | YAML for this version |
| `ddl_text` | STRING | Full DDL for this version |
| `detected_at` | TIMESTAMP | When detected |
| `yaml_spec_version` | STRING | Parsed version field |
| `change_type` | STRING | `NEW` or `CHANGED` |
| `previous_hash` | STRING | Previous hash (null for NEW) |

### `slom.metric_harvest_runs` (Audit Log)

| Column | Type | Description |
|--------|------|-------------|
| `run_id` | STRING | Unique run ID |
| `started_at` | TIMESTAMP | Run start |
| `finished_at` | TIMESTAMP | Run end |
| `duration_seconds` | DOUBLE | Duration |
| `catalogs_scanned` | BIGINT | Catalogs scanned |
| `schemas_scanned` | BIGINT | Schemas scanned |
| `views_scanned` | BIGINT | Views examined |
| `metric_views_found` | BIGINT | Metric views found |
| `new_metrics` | BIGINT | New discoveries |
| `changed_metrics` | BIGINT | Changed definitions |
| `unchanged_metrics` | BIGINT | No changes |
| `errors` | BIGINT | Error count |
| `status` | STRING | `SUCCESS` or `COMPLETED_WITH_ERRORS` |
| `error_details` | STRING | Error messages |
| `config_snapshot` | STRING | JSON config used |

## Configuration Parameters

| Parameter | Description | Default | Example |
|-----------|-------------|---------|---------|
| `catalog_allowlist` | Catalogs to scan (comma-separated) | Required | `main,analytics` |
| `schema_allowlist` | Schemas to scan (`*` for all) | `*` | `*` or `metrics,finance` |
| `schema_denylist` | Schemas to exclude | Empty | `sandbox,temp` |
| `exclude_system_schemas` | Exclude `information_schema`, etc. | `true` | `true` |
| `target_catalog` | Where SLOM tables live | Required | `main` |
| `target_schema` | Schema for SLOM tables | `slom` | `slom` |
| `dry_run` | Run without writing | `false` | `false` |

## Usage

### Manual Run (Interactive)

1. Import the notebook into your Databricks workspace
2. Attach to a cluster with Unity Catalog access
3. Configure widgets at the top:
   - Set `catalog_allowlist` to your catalogs
   - Adjust other parameters as needed
4. Run All

### Scheduled Run (Workflow)

**Option A: Using Databricks Asset Bundles**

Add to your `databricks.yml`:

```yaml
resources:
  jobs:
    slom_metric_harvester:
      name: "SLOM Metric Harvester"
      schedule:
        quartz_cron_expression: "0 0 * * * ?"  # Hourly
        timezone_id: "UTC"
      tasks:
        - task_key: "harvest_metrics"
          notebook_task:
            notebook_path: "${workspace.file_path}/notebooks/metric_harvester"
            base_parameters:
              catalog_allowlist: "main,analytics"
              schema_allowlist: "*"
              target_catalog: "main"
              target_schema: "slom"
          environment_key: "default"  # Serverless
```

**Option B: Using Databricks CLI**

```bash
# Create workflow from JSON
databricks jobs create --json '{
  "name": "SLOM Metric Harvester",
  "schedule": {
    "quartz_cron_expression": "0 0 * * * ?",
    "timezone_id": "UTC"
  },
  "tasks": [{
    "task_key": "harvest_metrics",
    "notebook_task": {
      "notebook_path": "/Workspace/Users/your@email.com/notebooks/metric_harvester",
      "base_parameters": {
        "catalog_allowlist": "main,analytics",
        "schema_allowlist": "*",
        "target_catalog": "main",
        "target_schema": "slom"
      }
    },
    "environment_key": "default"
  }]
}'
```

**Option C: Using UI**

1. Go to **Workflows** in Databricks
2. Click **Create Job**
3. Add a notebook task pointing to `metric_harvester`
4. Configure parameters
5. Set schedule (hourly recommended)
6. Enable notifications on failure

## Metric View Format

The harvester identifies views that match this pattern:

```sql
CREATE VIEW my_catalog.my_schema.my_metric
WITH METRICS
LANGUAGE YAML
AS $$
name: "Monthly Revenue"
version: "1.0"
description: "Total monthly revenue across all channels"
expression: "SUM(amount)"
dimensions:
  - date
  - region
  - channel
filters:
  - "status = 'completed'"
$$;
```

### Detection Logic

A view is classified as a **Metric View** if its DDL contains both:
- `WITH METRICS` (case-insensitive)
- `LANGUAGE YAML` (case-insensitive)

### YAML Extraction

The YAML is extracted from between `$$` delimiters using regex:

```python
YAML_PATTERN = re.compile(r"\$\$(.*?)\$\$", re.DOTALL)
```

### Hash Computation

Content hash is computed on the extracted YAML only:

```python
hashlib.sha256(yaml_definition.encode("utf-8")).hexdigest()
```

## Lifecycle Management

The harvester **does not modify** these fields (they're managed by the SLOM app):

- `lifecycle_status` - Defaults to `'draft'` on first discovery
- `owner` - Set by app/users
- `steward` - Set by app/users
- `certified_at` - Set when status changes to `'certified'`
- `deprecated_at` - Set when status changes to `'deprecated'`

The app updates these via its own logic (approval workflows, etc.).

## Idempotency

The harvester is fully idempotent:

- **New metrics**: Inserted with `lifecycle_status = 'draft'`
- **Changed metrics**: Definition updated, lifecycle preserved
- **Unchanged metrics**: Only `last_harvested_at` updated
- **Missing metrics**: Not deleted (intentional - handles temporary unavailability)

## Error Handling

- Per-view errors are caught and logged
- Harvest continues on individual failures
- Error count and details recorded in `metric_harvest_runs`
- Status is `COMPLETED_WITH_ERRORS` if any errors occurred

## Monitoring

Query the audit table for operational metrics:

```sql
-- Recent harvest runs
SELECT * FROM main.slom.metric_harvest_runs
ORDER BY started_at DESC
LIMIT 10;

-- Failed runs in last 24 hours
SELECT * FROM main.slom.metric_harvest_runs
WHERE status != 'SUCCESS'
  AND started_at > current_timestamp() - INTERVAL 24 HOURS;

-- Metrics changed recently
SELECT * FROM main.slom.metric_versions
WHERE detected_at > current_timestamp() - INTERVAL 7 DAYS
ORDER BY detected_at DESC;

-- Metrics by lifecycle status
SELECT lifecycle_status, COUNT(*) as count
FROM main.slom.metric_registry
GROUP BY lifecycle_status;
```

## Troubleshooting

### No metrics found

1. Check `catalog_allowlist` includes correct catalogs
2. Verify you have access to the catalogs/schemas
3. Confirm metric views exist and contain `WITH METRICS` + `LANGUAGE YAML`
4. Run with `dry_run = true` to see what would be scanned

### DDL extraction fails

1. Some views may have null `view_definition` in information_schema
2. Harvester falls back to `SHOW CREATE TABLE` automatically
3. Check cluster has permissions to run DDL commands

### Version history not updating

1. Verify `definition_hash` is changing (YAML content must differ)
2. Whitespace-only changes will change the hash
3. Check `metric_versions` table for recent entries

## Performance Considerations

- **Serverless compute**: Recommended for scheduled runs
- **Single node**: Sufficient for most environments (< 10K views)
- **Parallelization**: Not needed unless scanning 100K+ views
- **Incremental**: Full scan is fast; incremental optional for very large catalogs

## Integration with SLOM App

The SLOM app reads from these Delta tables via Lakebase:

```python
# In the SLOM backend
df = spark.table("main.slom.metric_registry")
metrics = df.filter(F.col("lifecycle_status") == "certified").collect()
```

The app can update lifecycle status:

```sql
UPDATE main.slom.metric_registry
SET lifecycle_status = 'certified',
    certified_at = current_timestamp()
WHERE metric_id = 'catalog.schema.my_metric';
```

## Files

- `metric_harvester.py` - Main harvester notebook
- `workflow_config.yml` - Workflow configuration reference
- `README.md` - This documentation
