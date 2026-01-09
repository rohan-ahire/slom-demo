"""Registry routes - reads from Delta tables populated by the harvester."""
import os
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query
from datetime import datetime

router = APIRouter()

# Registry table configuration
REGISTRY_CATALOG = os.getenv("SLOM_CATALOG", "users")
REGISTRY_SCHEMA = os.getenv("SLOM_SCHEMA", "slom")

# Mock data for when Delta tables aren't available
MOCK_REGISTRY_METRICS = [
    {
        "id": "users.rohan_ahire.sales_metric_view",
        "name": "sales_metric_view",
        "domain": "users.rohan_ahire",
        "status": "draft",
        "description": "Sales metrics with customer dimensions",
        "definition_text": """version: 0.1

source: users.rohan_ahire.fact_sales

joins:
  - name: dim_customer
    source: users.rohan_ahire.dim_customer
    on: source.customer_id = dim_customer.customer_id

dimensions:
  - name: customer_id
    expr: customer_id
  - name: location_id
    expr: location_id
  - name: sales_date
    expr: sales_date
  - name: customer_name
    expr: dim_customer.customer_name

measures:
  - name: sales_count
    expr: count(*)
  - name: sales_amount
    expr: sum(amount)
  - name: unique_customer_count
    expr: count(distinct customer_id)""",
        "owner": "rohan.ahire@databricks.com",
        "owner_name": "rohan.ahire@databricks.com",
        "steward": None,
        "steward_name": None,
        "version": "0.1",
        "source_table": "users.rohan_ahire.fact_sales",
        "definition_hash": "abc123def456",
        "created_at": "2025-08-06T16:46:46Z",
        "updated_at": "2025-08-06T16:46:46Z",
        "last_harvested_at": None
    }
]


def get_sql_connection():
    """Get a Databricks SQL connection for querying Delta tables."""
    try:
        from databricks import sql
        
        # In Databricks Apps, credentials are available via environment
        host = os.getenv("DATABRICKS_HOST") or os.getenv("DATABRICKS_SERVER_HOSTNAME")
        http_path = os.getenv("DATABRICKS_HTTP_PATH") or os.getenv("DATABRICKS_SQL_WAREHOUSE_HTTP_PATH")
        token = os.getenv("DATABRICKS_TOKEN") or os.getenv("DATABRICKS_API_TOKEN")
        
        if not all([host, http_path, token]):
            print(f"SQL connection missing config: host={bool(host)}, http_path={bool(http_path)}, token={bool(token)}")
            return None
            
        connection = sql.connect(
            server_hostname=host,
            http_path=http_path,
            access_token=token
        )
        return connection
    except Exception as e:
        print(f"Warning: Could not connect to Databricks SQL: {e}")
        return None


def query_via_sdk(query: str) -> List[dict]:
    """Query Delta tables using Databricks SDK (Statement Execution API)."""
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service.sql import StatementState
        import time
        
        # Try to get WorkspaceClient - in Databricks Apps, credentials should be automatic
        w = WorkspaceClient()
        
        # Use configured warehouse ID if available
        warehouse_id = os.getenv("SLOM_SQL_WAREHOUSE_ID")
        
        if not warehouse_id:
            # Fall back to finding a running warehouse
            warehouses = list(w.warehouses.list())
            if not warehouses:
                print("No SQL warehouses available")
                return []
            
            # Prefer serverless, then running, then any
            warehouse = None
            for wh in warehouses:
                if wh.enable_serverless_compute:
                    warehouse = wh
                    break
            if not warehouse:
                for wh in warehouses:
                    if wh.state and str(wh.state).endswith('RUNNING'):
                        warehouse = wh
                        break
            if not warehouse:
                warehouse = warehouses[0]
            warehouse_id = warehouse.id
        
        print(f"Using warehouse ID: {warehouse_id}")
        
        # Execute statement
        response = w.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=query,
            wait_timeout="30s"
        )
        
        # Wait for completion if needed
        max_wait = 30
        waited = 0
        while response.status.state in [StatementState.PENDING, StatementState.RUNNING] and waited < max_wait:
            time.sleep(1)
            waited += 1
            response = w.statement_execution.get_statement(response.statement_id)
        
        if response.status.state != StatementState.SUCCEEDED:
            print(f"Query failed: {response.status.error}")
            return []
        
        if not response.result or not response.result.data_array:
            print(f"Query returned no data")
            return []
        
        # Get column names from schema
        columns = [col.name for col in response.manifest.schema.columns]
        
        # Convert to list of dicts
        results = []
        for row in response.result.data_array:
            results.append(dict(zip(columns, row)))
        
        print(f"Query returned {len(results)} rows")
        return results
        
    except Exception as e:
        print(f"SDK query error: {e}")
        import traceback
        traceback.print_exc()
        return []


def query_delta_table(query: str) -> List[dict]:
    """Execute a query against Delta tables and return results as dicts."""
    # Try SQL connector first
    connection = get_sql_connection()
    if connection:
        try:
            cursor = connection.cursor()
            cursor.execute(query)
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            cursor.close()
            connection.close()
            return [dict(zip(columns, row)) for row in rows]
        except Exception as e:
            print(f"SQL connector query error: {e}")
    
    # Fall back to SDK
    return query_via_sdk(query)


@router.get("/metrics")
async def list_registry_metrics(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by lifecycle status"),
    limit: int = Query(100, description="Max results"),
    use_mock: bool = Query(False, description="Use mock data for demo")
):
    """
    List all metrics from the harvested registry.
    Reads from users.slom.metric_view_registry Delta table (v2).
    Falls back to mock data if tables don't exist.
    """
    # Try v2 table first (metric_view_registry)
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    
    where_clause = ""
    if status_filter:
        where_clause = f"WHERE lifecycle_status = '{status_filter}'"
    
    query = f"""
    SELECT 
        metric_view_id as id,
        catalog_name,
        schema_name,
        view_name as name,
        full_name,
        yaml_definition,
        definition_hash,
        yaml_spec_version as version,
        lifecycle_status as status,
        owner,
        source_table,
        last_harvested_at,
        created_at,
        updated_at
    FROM {table}
    {where_clause}
    ORDER BY updated_at DESC
    LIMIT {limit}
    """
    
    results = query_delta_table(query)
    
    # If no results from Delta, check if we can connect at all
    if not results:
        print(f"No results from Delta table query. Trying fallback...")
        
        # Try querying with simpler query
        simple_query = f"SELECT * FROM {table} LIMIT 10"
        results = query_delta_table(simple_query)
        
        if not results:
            print("Still no results, returning mock data")
            metrics = MOCK_REGISTRY_METRICS.copy()
            if status_filter:
                metrics = [m for m in metrics if m.get("status") == status_filter]
            return metrics
    
    # Transform for UI compatibility
    metrics = []
    for row in results:
        metrics.append({
            "id": row.get("id"),
            "name": row.get("name"),
            "domain": f"{row.get('catalog_name')}.{row.get('schema_name')}",
            "status": row.get("status", "draft"),
            "description": extract_description(row.get("yaml_definition")),
            "definition_text": row.get("yaml_definition"),
            "logic_text": None,
            "owner": row.get("owner"),
            "owner_name": row.get("owner", "Unknown"),
            "steward": row.get("steward"),
            "steward_name": row.get("steward"),
            "version": row.get("version") or "1",
            "source_table": row.get("source_table"),
            "definition_hash": row.get("definition_hash"),
            "created_at": str(row.get("created_at")) if row.get("created_at") else None,
            "updated_at": str(row.get("updated_at")) if row.get("updated_at") else None,
            "last_harvested_at": str(row.get("last_harvested_at")) if row.get("last_harvested_at") else None
        })
    
    return metrics


@router.get("/metrics/{metric_id}")
async def get_registry_metric(metric_id: str):
    """Get a single metric view from the registry by ID (metric_view_id)."""
    # Query the v2 metric_view_registry table
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    
    query = f"""
    SELECT *
    FROM {table}
    WHERE metric_view_id = '{metric_id}'
    """
    
    results = query_delta_table(query)
    
    # Fallback to mock data
    if not results:
        for m in MOCK_REGISTRY_METRICS:
            if m["id"] == metric_id:
                return m
        raise HTTPException(status_code=404, detail="Metric view not found")
    
    row = results[0]
    return {
        "id": row.get("metric_view_id"),
        "metric_view_id": row.get("metric_view_id"),
        "name": row.get("view_name"),
        "view_name": row.get("view_name"),
        "catalog_name": row.get("catalog_name"),
        "schema_name": row.get("schema_name"),
        "domain": f"{row.get('catalog_name')}.{row.get('schema_name')}",
        "status": row.get("lifecycle_status", "draft"),
        "lifecycle_status": row.get("lifecycle_status", "draft"),
        "description": extract_description(row.get("yaml_definition")),
        "definition_text": row.get("yaml_definition"),
        "yaml_definition": row.get("yaml_definition"),
        "owner": row.get("owner"),
        "owner_name": row.get("owner", "Unknown"),
        "version": row.get("yaml_spec_version") or "0.1",
        "yaml_spec_version": row.get("yaml_spec_version"),
        "source_table": row.get("source_table"),
        "definition_hash": row.get("definition_hash"),
        "created_at": str(row.get("created_at")) if row.get("created_at") else None,
        "updated_at": str(row.get("updated_at")) if row.get("updated_at") else None,
        "last_harvested_at": str(row.get("last_harvested_at")) if row.get("last_harvested_at") else None
    }


@router.get("/versions")
async def list_registry_versions(
    metric_id: Optional[str] = Query(None, description="Filter by metric ID"),
    limit: int = Query(50, description="Max results")
):
    """List version history from the harvested registry."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_versions"
    
    where_clause = ""
    if metric_id:
        where_clause = f"WHERE metric_id = '{metric_id}'"
    
    query = f"""
    SELECT 
        metric_id,
        definition_hash,
        yaml_definition,
        detected_at,
        yaml_spec_version as version,
        change_type,
        previous_hash
    FROM {table}
    {where_clause}
    ORDER BY detected_at DESC
    LIMIT {limit}
    """
    
    results = query_delta_table(query)
    
    # Return empty list if no Delta connection
    if not results:
        return []
    
    return results


@router.get("/harvest-runs")
async def list_harvest_runs(limit: int = Query(10, description="Max results")):
    """List recent harvest runs for observability."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_harvest_runs"
    
    query = f"""
    SELECT *
    FROM {table}
    ORDER BY started_at DESC
    LIMIT {limit}
    """
    
    results = query_delta_table(query)
    
    # Return empty list if no Delta connection
    if not results:
        return []
    
    return results


@router.get("/stats")
async def get_registry_stats():
    """Get summary statistics from the registry."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_registry"
    
    query = f"""
    SELECT 
        COUNT(*) as total_metrics,
        SUM(CASE WHEN lifecycle_status = 'certified' THEN 1 ELSE 0 END) as certified,
        SUM(CASE WHEN lifecycle_status = 'draft' THEN 1 ELSE 0 END) as draft,
        SUM(CASE WHEN lifecycle_status = 'deprecated' THEN 1 ELSE 0 END) as deprecated,
        COUNT(DISTINCT CONCAT(catalog_name, '.', schema_name)) as domains
    FROM {table}
    """
    
    results = query_delta_table(query)
    
    if results:
        row = results[0]
        return {
            "total_metrics": row.get("total_metrics", 0),
            "certified": row.get("certified", 0),
            "draft": row.get("draft", 0),
            "deprecated": row.get("deprecated", 0),
            "domains": row.get("domains", 0)
        }
    
    # Return mock stats
    return {
        "total_metrics": len(MOCK_REGISTRY_METRICS),
        "certified": 0,
        "draft": len(MOCK_REGISTRY_METRICS),
        "deprecated": 0,
        "domains": 1
    }


@router.get("/debug")
async def debug_connection():
    """Debug endpoint to check SQL connection status and test queries."""
    import os
    
    env_vars = {
        "DATABRICKS_HOST": os.getenv("DATABRICKS_HOST", "")[:30] + "..." if os.getenv("DATABRICKS_HOST") else None,
        "DATABRICKS_SERVER_HOSTNAME": bool(os.getenv("DATABRICKS_SERVER_HOSTNAME")),
        "DATABRICKS_HTTP_PATH": bool(os.getenv("DATABRICKS_HTTP_PATH")),
        "DATABRICKS_SQL_WAREHOUSE_HTTP_PATH": bool(os.getenv("DATABRICKS_SQL_WAREHOUSE_HTTP_PATH")),
        "DATABRICKS_TOKEN": "present" if os.getenv("DATABRICKS_TOKEN") else None,
        "DATABRICKS_API_TOKEN": "present" if os.getenv("DATABRICKS_API_TOKEN") else None,
    }
    
    # Test SQL connector
    sql_connector_status = "not_attempted"
    connection = get_sql_connection()
    if connection:
        try:
            cursor = connection.cursor()
            cursor.execute("SELECT 1")
            cursor.close()
            connection.close()
            sql_connector_status = "connected"
        except Exception as e:
            sql_connector_status = f"error: {str(e)[:100]}"
    else:
        sql_connector_status = "no_connection"
    
    # Test SDK
    sdk_status = "not_attempted"
    sdk_warehouses = []
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        warehouses = list(w.warehouses.list())
        sdk_warehouses = [{"id": wh.id, "name": wh.name, "state": str(wh.state)} for wh in warehouses[:5]]
        sdk_status = f"found {len(warehouses)} warehouses"
    except Exception as e:
        sdk_status = f"error: {str(e)[:100]}"
    
    # Try to query the table
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    query_result = "not_attempted"
    row_count = 0
    try:
        results = query_delta_table(f"SELECT COUNT(*) as cnt FROM {table}")
        if results:
            row_count = results[0].get("cnt", 0)
            query_result = f"success: {row_count} rows"
        else:
            query_result = "empty_result"
    except Exception as e:
        query_result = f"error: {str(e)[:100]}"
    
    return {
        "env_vars": env_vars,
        "sql_connector_status": sql_connector_status,
        "sdk_status": sdk_status,
        "sdk_warehouses": sdk_warehouses,
        "target_catalog": REGISTRY_CATALOG,
        "target_schema": REGISTRY_SCHEMA,
        "table_query_result": query_result,
        "row_count": row_count,
        "mock_metrics_available": len(MOCK_REGISTRY_METRICS)
    }


def extract_description(yaml_text: Optional[str]) -> str:
    """Extract a description from YAML text for display."""
    if not yaml_text:
        return "No description"
    
    import re
    # Try to find description field
    match = re.search(r"(?m)^\s*description\s*:\s*['\"]?(.+?)['\"]?\s*$", yaml_text)
    if match:
        return match.group(1).strip()
    
    # Try to find name field
    match = re.search(r"(?m)^\s*name\s*:\s*['\"]?(.+?)['\"]?\s*$", yaml_text)
    if match:
        return f"Metric: {match.group(1).strip()}"
    
    # Return first line as summary
    first_line = yaml_text.strip().split('\n')[0]
    return first_line[:100] if first_line else "No description"


# ============================================================================
# V2 Endpoints - Detailed metric components from harvester v2
# ============================================================================

@router.get("/views")
async def list_metric_views(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by lifecycle status"),
    limit: int = Query(100, description="Max results")
):
    """List all metric views from the registry."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    
    where_clause = ""
    if status_filter:
        where_clause = f"WHERE lifecycle_status = '{status_filter}'"
    
    query = f"""
    SELECT *
    FROM {table}
    {where_clause}
    ORDER BY updated_at DESC
    LIMIT {limit}
    """
    
    return query_delta_table(query) or []


@router.get("/views/{metric_view_id}/measures")
async def list_view_measures(metric_view_id: str):
    """List all measures (metrics) for a specific metric view."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metrics"
    
    query = f"""
    SELECT 
        metric_id,
        metric_view_id,
        metric_name,
        metric_expr,
        metric_description,
        aggregation_type,
        filter_spec,
        window_spec,
        definition_hash,
        extracted_at
    FROM {table}
    WHERE metric_view_id = '{metric_view_id}'
    ORDER BY metric_name
    """
    
    return query_delta_table(query) or []


@router.get("/views/{metric_view_id}/dimensions")
async def list_view_dimensions(metric_view_id: str):
    """List all dimensions for a specific metric view."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_dimensions"
    
    query = f"""
    SELECT 
        metric_view_id,
        dimension_name,
        dimension_expr,
        dimension_description,
        extracted_at
    FROM {table}
    WHERE metric_view_id = '{metric_view_id}'
    ORDER BY dimension_name
    """
    
    return query_delta_table(query) or []


@router.get("/views/{metric_view_id}/joins")
async def list_view_joins(metric_view_id: str):
    """List all joins for a specific metric view."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_joins"
    
    query = f"""
    SELECT 
        metric_view_id,
        join_name,
        join_source,
        join_condition,
        join_type,
        join_alias,
        extracted_at
    FROM {table}
    WHERE metric_view_id = '{metric_view_id}'
    ORDER BY join_name
    """
    
    return query_delta_table(query) or []


@router.get("/views/{metric_view_id}/dependencies")
async def list_view_dependencies(metric_view_id: str):
    """List all dependencies for metrics in a specific metric view."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_dependencies"
    
    query = f"""
    SELECT 
        metric_id,
        dependency_type,
        dependency_value,
        resolved_from,
        extracted_at
    FROM {table}
    WHERE metric_id LIKE '{metric_view_id}::%'
    ORDER BY dependency_type, dependency_value
    """
    
    return query_delta_table(query) or []


@router.get("/views/{metric_view_id}/detail")
async def get_view_detail(metric_view_id: str):
    """Get complete detail for a metric view including measures, dimensions, joins, dependencies."""
    # Get the base view info
    view_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    view_query = f"SELECT * FROM {view_table} WHERE metric_view_id = '{metric_view_id}'"
    views = query_delta_table(view_query)
    
    if not views:
        raise HTTPException(status_code=404, detail="Metric view not found")
    
    view = views[0]
    
    # Get measures
    measures = await list_view_measures(metric_view_id)
    
    # Get dimensions
    dimensions = await list_view_dimensions(metric_view_id)
    
    # Get joins
    joins = await list_view_joins(metric_view_id)
    
    # Get dependencies
    dependencies = await list_view_dependencies(metric_view_id)
    
    return {
        "view": view,
        "measures": measures,
        "dimensions": dimensions,
        "joins": joins,
        "dependencies": dependencies
    }


@router.get("/measures")
async def list_all_measures(limit: int = Query(100, description="Max results")):
    """List all individual measures (metrics) across all views."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metrics"
    
    query = f"""
    SELECT 
        m.metric_id,
        m.metric_view_id,
        m.metric_name,
        m.metric_expr,
        m.metric_description,
        m.aggregation_type,
        m.filter_spec,
        m.window_spec,
        m.definition_hash,
        m.extracted_at,
        v.lifecycle_status,
        v.source_table,
        v.owner
    FROM {table} m
    LEFT JOIN {REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry v
        ON m.metric_view_id = v.metric_view_id
    ORDER BY m.extracted_at DESC
    LIMIT {limit}
    """
    
    return query_delta_table(query) or []


@router.get("/dependencies")
async def list_all_dependencies(
    dependency_type: Optional[str] = Query(None, description="Filter by type (TABLE, COLUMN, JOIN)"),
    limit: int = Query(200, description="Max results")
):
    """List all metric dependencies for lineage."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_dependencies"
    
    where_clause = ""
    if dependency_type:
        where_clause = f"WHERE dependency_type = '{dependency_type}'"
    
    query = f"""
    SELECT *
    FROM {table}
    {where_clause}
    ORDER BY metric_id, dependency_type
    LIMIT {limit}
    """
    
    return query_delta_table(query) or []


@router.get("/harvest-runs-v2")
async def list_harvest_runs_v2(limit: int = Query(10, description="Max results")):
    """List recent v2 harvest runs with detailed counts."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_harvest_runs_v2"
    
    query = f"""
    SELECT *
    FROM {table}
    ORDER BY started_at DESC
    LIMIT {limit}
    """
    
    return query_delta_table(query) or []


# ============================================================================
# Certification Endpoints
# ============================================================================

@router.post("/measures/{metric_id}/request-certification")
async def request_measure_certification(metric_id: str, body: dict = {}):
    """
    Request certification for a measure.
    This sets status to 'pending_certification' - requires approval to become 'certified'.
    """
    from datetime import datetime
    
    metrics_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metrics"
    views_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    
    # Get current measure to find its metric_view_id
    measure_query = f"SELECT metric_id, metric_view_id FROM {metrics_table} WHERE metric_id = '{metric_id}'"
    measures = query_delta_table(measure_query)
    
    if not measures:
        raise HTTPException(status_code=404, detail="Measure not found")
    
    metric_view_id = measures[0].get("metric_view_id")
    requester = body.get("requester", "unknown")
    
    try:
        # Update to pending_certification status
        update_query = f"""
        UPDATE {views_table}
        SET lifecycle_status = 'pending_certification',
            updated_at = current_timestamp()
        WHERE metric_view_id = '{metric_view_id}'
        """
        
        execute_update(update_query)
        
        return {
            "status": "success",
            "message": f"Certification requested for {metric_id}",
            "metric_view_id": metric_view_id,
            "new_status": "pending_certification",
            "requested_at": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Certification request failed: {str(e)}")


@router.post("/views/{metric_view_id}/approve-certification")
async def approve_certification(metric_view_id: str, body: dict = {}):
    """
    Approve certification for a metric view (Steward/Admin only).
    Changes status from 'pending_certification' to 'certified'.
    """
    from datetime import datetime
    
    views_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    
    # Check current status
    check_query = f"SELECT lifecycle_status FROM {views_table} WHERE metric_view_id = '{metric_view_id}'"
    results = query_delta_table(check_query)
    
    if not results:
        raise HTTPException(status_code=404, detail="Metric view not found")
    
    current_status = results[0].get("lifecycle_status", "draft")
    
    if current_status != "pending_certification":
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot approve: status is '{current_status}', expected 'pending_certification'"
        )
    
    approver = body.get("approver", "unknown")
    
    try:
        # Update to certified status
        update_query = f"""
        UPDATE {views_table}
        SET lifecycle_status = 'certified',
            certified_at = current_timestamp(),
            updated_at = current_timestamp()
        WHERE metric_view_id = '{metric_view_id}'
        """
        
        execute_update(update_query)
        
        return {
            "status": "success",
            "message": f"Certification approved for {metric_view_id}",
            "metric_view_id": metric_view_id,
            "new_status": "certified",
            "approved_at": datetime.utcnow().isoformat(),
            "approved_by": approver
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Certification approval failed: {str(e)}")


@router.post("/views/{metric_view_id}/reject-certification")
async def reject_certification(metric_view_id: str, body: dict = {}):
    """
    Reject certification request (Steward/Admin only).
    Changes status from 'pending_certification' back to 'draft'.
    """
    from datetime import datetime
    
    views_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    
    reason = body.get("reason", "")
    
    try:
        update_query = f"""
        UPDATE {views_table}
        SET lifecycle_status = 'draft',
            updated_at = current_timestamp()
        WHERE metric_view_id = '{metric_view_id}'
        """
        
        execute_update(update_query)
        
        return {
            "status": "success",
            "message": f"Certification rejected for {metric_view_id}",
            "metric_view_id": metric_view_id,
            "new_status": "draft",
            "reason": reason,
            "rejected_at": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Certification rejection failed: {str(e)}")


@router.get("/pending-certifications")
async def list_pending_certifications():
    """List all metric views pending certification approval."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    
    query = f"""
    SELECT *
    FROM {table}
    WHERE lifecycle_status = 'pending_certification'
    ORDER BY updated_at DESC
    """
    
    return query_delta_table(query) or []


# Keep old endpoint for backward compatibility but redirect to request
@router.post("/measures/{metric_id}/certify")
async def certify_measure(metric_id: str, body: dict = {}):
    """
    Request certification for a measure (redirects to request-certification).
    """
    return await request_measure_certification(metric_id, body)


def execute_update(query: str) -> bool:
    """Execute an UPDATE/INSERT query via the SDK."""
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service.sql import StatementState
        
        w = WorkspaceClient()
        warehouse_id = os.getenv("SLOM_SQL_WAREHOUSE_ID")
        
        if not warehouse_id:
            print("No warehouse ID configured for updates")
            return False
        
        response = w.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=query,
            wait_timeout="30s"
        )
        
        if response.status.state == StatementState.SUCCEEDED:
            return True
        else:
            print(f"Update failed: {response.status.error}")
            return False
            
    except Exception as e:
        print(f"Execute update error: {e}")
        raise e
