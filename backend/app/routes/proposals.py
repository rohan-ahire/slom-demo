"""
SLOM Metric Proposals API

Endpoints for the Define + Implement workflow:
- Business users create/edit metric proposals (logical definitions)
- Analysts review and bind proposals to physical UC artifacts
- Reconciliation links logical to physical after harvest
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import uuid
import json
import os

router = APIRouter(prefix="/proposals", tags=["proposals"])

# Configuration
REGISTRY_CATALOG = os.getenv("SLOM_REGISTRY_CATALOG", "users")
REGISTRY_SCHEMA = os.getenv("SLOM_REGISTRY_SCHEMA", "slom")

# ============================================================================
# Pydantic Models
# ============================================================================

class ProposalCreate(BaseModel):
    """Create a new metric proposal."""
    metric_name_logical: str
    business_definition: Optional[str] = None
    purpose: Optional[str] = None
    unit_of_measure: Optional[str] = None
    grain: Optional[str] = None
    scope_notes: Optional[str] = None
    expected_dimensions: Optional[List[str]] = None
    validation_notes: Optional[str] = None
    domain: Optional[str] = None
    owner_email: Optional[str] = None


class ProposalUpdate(BaseModel):
    """Update an existing proposal."""
    metric_name_logical: Optional[str] = None
    business_definition: Optional[str] = None
    purpose: Optional[str] = None
    unit_of_measure: Optional[str] = None
    grain: Optional[str] = None
    scope_notes: Optional[str] = None
    expected_dimensions: Optional[List[str]] = None
    validation_notes: Optional[str] = None
    domain: Optional[str] = None
    owner_email: Optional[str] = None


class ViewProposal(BaseModel):
    """Propose a new metric view (optional)."""
    proposed_source_table: Optional[str] = None
    proposed_joins: Optional[List[dict]] = None
    proposed_dimensions: Optional[List[dict]] = None
    proposed_measures: Optional[List[dict]] = None


class AnalystReview(BaseModel):
    """Analyst review decision."""
    decision: str  # ACCEPTED|NEEDS_INFO|REJECTED
    notes: Optional[str] = None


class BindingCreate(BaseModel):
    """Bind proposal to physical UC artifact."""
    metric_view_id: str
    uc_measure_name: str
    notes: Optional[str] = None


# ============================================================================
# Helper Functions
# ============================================================================

def get_current_user_email() -> str:
    """Get current user email from Databricks context or demo mode."""
    # In Databricks Apps, this would come from the auth context
    # For now, use environment or default
    return os.getenv("SLOM_USER_EMAIL", "demo.user@databricks.com")


def query_delta(query: str) -> List[dict]:
    """Execute a query against Delta tables via Databricks SDK."""
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service.sql import StatementState
        
        w = WorkspaceClient()
        warehouse_id = os.getenv("SLOM_SQL_WAREHOUSE_ID")
        
        if not warehouse_id:
            print("No SQL warehouse configured")
            return []
        
        response = w.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=query,
            wait_timeout="30s"
        )
        
        if response.status.state == StatementState.SUCCEEDED:
            if response.result and response.result.data_array:
                columns = [col.name for col in response.manifest.schema.columns]
                return [dict(zip(columns, row)) for row in response.result.data_array]
        return []
    except Exception as e:
        print(f"Query error: {e}")
        return []


def execute_sql(query: str) -> bool:
    """Execute an INSERT/UPDATE/DELETE statement."""
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service.sql import StatementState
        
        w = WorkspaceClient()
        warehouse_id = os.getenv("SLOM_SQL_WAREHOUSE_ID")
        
        if not warehouse_id:
            return False
        
        response = w.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=query,
            wait_timeout="30s"
        )
        
        return response.status.state == StatementState.SUCCEEDED
    except Exception as e:
        print(f"Execute error: {e}")
        raise e


def log_reconciliation_event(
    proposal_id: str,
    metric_view_id: Optional[str],
    uc_measure_name: Optional[str],
    event_type: str,
    event_detail: Optional[dict] = None,
    actor_email: Optional[str] = None
):
    """Log a reconciliation event."""
    event_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    detail_json = json.dumps(event_detail) if event_detail else None
    
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_reconciliation_events"
    
    query = f"""
    INSERT INTO {table} (event_id, proposal_id, metric_view_id, uc_measure_name, event_type, event_detail, event_at, actor_email)
    VALUES (
        '{event_id}',
        {f"'{proposal_id}'" if proposal_id else 'NULL'},
        {f"'{metric_view_id}'" if metric_view_id else 'NULL'},
        {f"'{uc_measure_name}'" if uc_measure_name else 'NULL'},
        '{event_type}',
        {f"'{detail_json}'" if detail_json else 'NULL'},
        TIMESTAMP '{now}',
        {f"'{actor_email}'" if actor_email else 'NULL'}
    )
    """
    
    try:
        execute_sql(query)
    except Exception as e:
        print(f"Failed to log reconciliation event: {e}")


# ============================================================================
# Business User Endpoints
# ============================================================================

@router.post("")
async def create_proposal(proposal: ProposalCreate):
    """Create a new metric proposal (logical definition)."""
    proposal_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    user_email = get_current_user_email()
    
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
    
    expected_dims_json = json.dumps(proposal.expected_dimensions) if proposal.expected_dimensions else None
    
    query = f"""
    INSERT INTO {table} (
        proposal_id, proposal_status, lifecycle_state,
        metric_name_logical, business_definition, purpose,
        unit_of_measure, grain, scope_notes,
        expected_dimensions_json, validation_notes, domain,
        owner_email, created_by_email, created_at, updated_at
    ) VALUES (
        '{proposal_id}', 'DRAFT', 'Draft',
        '{proposal.metric_name_logical.replace("'", "''")}',
        {f"'{proposal.business_definition.replace(chr(39), chr(39)+chr(39))}'" if proposal.business_definition else 'NULL'},
        {f"'{proposal.purpose.replace(chr(39), chr(39)+chr(39))}'" if proposal.purpose else 'NULL'},
        {f"'{proposal.unit_of_measure}'" if proposal.unit_of_measure else 'NULL'},
        {f"'{proposal.grain}'" if proposal.grain else 'NULL'},
        {f"'{proposal.scope_notes.replace(chr(39), chr(39)+chr(39))}'" if proposal.scope_notes else 'NULL'},
        {f"'{expected_dims_json}'" if expected_dims_json else 'NULL'},
        {f"'{proposal.validation_notes.replace(chr(39), chr(39)+chr(39))}'" if proposal.validation_notes else 'NULL'},
        {f"'{proposal.domain}'" if proposal.domain else 'NULL'},
        '{proposal.owner_email or user_email}',
        '{user_email}',
        TIMESTAMP '{now}',
        TIMESTAMP '{now}'
    )
    """
    
    try:
        execute_sql(query)
        return {
            "proposal_id": proposal_id,
            "status": "created",
            "message": f"Proposal '{proposal.metric_name_logical}' created successfully"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create proposal: {str(e)}")


@router.get("")
async def list_proposals(
    mine: bool = Query(False, description="Only show my proposals"),
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(100, description="Max results")
):
    """List metric proposals."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
    
    conditions = []
    if mine:
        user_email = get_current_user_email()
        conditions.append(f"(owner_email = '{user_email}' OR created_by_email = '{user_email}')")
    if status:
        conditions.append(f"proposal_status = '{status}'")
    
    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    
    query = f"""
    SELECT *
    FROM {table}
    {where_clause}
    ORDER BY updated_at DESC
    LIMIT {limit}
    """
    
    results = query_delta(query)
    
    # Parse JSON fields
    for r in results:
        if r.get("expected_dimensions_json"):
            try:
                r["expected_dimensions"] = json.loads(r["expected_dimensions_json"])
            except:
                r["expected_dimensions"] = []
    
    return results


@router.get("/{proposal_id}")
async def get_proposal(proposal_id: str):
    """Get a specific proposal by ID."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
    
    query = f"SELECT * FROM {table} WHERE proposal_id = '{proposal_id}'"
    results = query_delta(query)
    
    if not results:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    proposal = results[0]
    
    # Parse JSON fields
    if proposal.get("expected_dimensions_json"):
        try:
            proposal["expected_dimensions"] = json.loads(proposal["expected_dimensions_json"])
        except:
            proposal["expected_dimensions"] = []
    
    # Get binding if exists (legacy)
    binding_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_bindings"
    binding_query = f"SELECT * FROM {binding_table} WHERE proposal_id = '{proposal_id}'"
    bindings = query_delta(binding_query)
    proposal["binding"] = bindings[0] if bindings else None
    
    # Get attachment if exists
    attachment_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_attachments"
    attachment_query = f"SELECT * FROM {attachment_table} WHERE proposal_id = '{proposal_id}'"
    attachments = query_delta(attachment_query)
    proposal["attachment"] = attachments[0] if attachments else None
    
    # Get view proposal if exists
    view_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_proposals"
    view_query = f"SELECT * FROM {view_table} WHERE proposal_id = '{proposal_id}'"
    view_proposals = query_delta(view_query)
    if view_proposals:
        vp = view_proposals[0]
        for field in ["proposed_joins_json", "proposed_dimensions_json", "proposed_measures_json"]:
            if vp.get(field):
                try:
                    vp[field.replace("_json", "")] = json.loads(vp[field])
                except:
                    pass
        proposal["view_proposal"] = vp
    
    return proposal


@router.patch("/{proposal_id}")
async def update_proposal(proposal_id: str, update: ProposalUpdate):
    """Update a draft proposal."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
    
    # Check proposal exists and is editable
    check_query = f"SELECT proposal_status FROM {table} WHERE proposal_id = '{proposal_id}'"
    results = query_delta(check_query)
    
    if not results:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    if results[0]["proposal_status"] not in ["DRAFT", "NEEDS_INFO"]:
        raise HTTPException(status_code=400, detail="Can only edit DRAFT or NEEDS_INFO proposals")
    
    # Build update
    updates = []
    now = datetime.utcnow().isoformat()
    
    if update.metric_name_logical is not None:
        updates.append(f"metric_name_logical = '{update.metric_name_logical.replace(chr(39), chr(39)+chr(39))}'")
    if update.business_definition is not None:
        updates.append(f"business_definition = '{update.business_definition.replace(chr(39), chr(39)+chr(39))}'")
    if update.purpose is not None:
        updates.append(f"purpose = '{update.purpose.replace(chr(39), chr(39)+chr(39))}'")
    if update.unit_of_measure is not None:
        updates.append(f"unit_of_measure = '{update.unit_of_measure}'")
    if update.grain is not None:
        updates.append(f"grain = '{update.grain}'")
    if update.scope_notes is not None:
        updates.append(f"scope_notes = '{update.scope_notes.replace(chr(39), chr(39)+chr(39))}'")
    if update.expected_dimensions is not None:
        updates.append(f"expected_dimensions_json = '{json.dumps(update.expected_dimensions)}'")
    if update.validation_notes is not None:
        updates.append(f"validation_notes = '{update.validation_notes.replace(chr(39), chr(39)+chr(39))}'")
    if update.domain is not None:
        updates.append(f"domain = '{update.domain}'")
    if update.owner_email is not None:
        updates.append(f"owner_email = '{update.owner_email}'")
    
    updates.append(f"updated_at = TIMESTAMP '{now}'")
    
    if not updates:
        return {"status": "no_changes"}
    
    update_query = f"""
    UPDATE {table}
    SET {', '.join(updates)}
    WHERE proposal_id = '{proposal_id}'
    """
    
    try:
        execute_sql(update_query)
        return {"status": "updated", "proposal_id": proposal_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update failed: {str(e)}")


@router.post("/{proposal_id}/submit")
async def submit_proposal(proposal_id: str):
    """Submit a proposal for analyst review."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
    now = datetime.utcnow().isoformat()
    
    query = f"""
    UPDATE {table}
    SET proposal_status = 'SUBMITTED',
        submitted_at = TIMESTAMP '{now}',
        updated_at = TIMESTAMP '{now}'
    WHERE proposal_id = '{proposal_id}'
    AND proposal_status IN ('DRAFT', 'NEEDS_INFO')
    """
    
    try:
        execute_sql(query)
        return {"status": "submitted", "proposal_id": proposal_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Submit failed: {str(e)}")


@router.post("/{proposal_id}/view-proposal")
async def add_view_proposal(proposal_id: str, view: ViewProposal):
    """Add a proposed metric view specification to a proposal."""
    view_proposal_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_proposals"
    
    query = f"""
    INSERT INTO {table} (
        view_proposal_id, proposal_id,
        proposed_source_table, proposed_joins_json,
        proposed_dimensions_json, proposed_measures_json,
        created_at, updated_at
    ) VALUES (
        '{view_proposal_id}', '{proposal_id}',
        {f"'{view.proposed_source_table}'" if view.proposed_source_table else 'NULL'},
        {f"'{json.dumps(view.proposed_joins)}'" if view.proposed_joins else 'NULL'},
        {f"'{json.dumps(view.proposed_dimensions)}'" if view.proposed_dimensions else 'NULL'},
        {f"'{json.dumps(view.proposed_measures)}'" if view.proposed_measures else 'NULL'},
        TIMESTAMP '{now}',
        TIMESTAMP '{now}'
    )
    """
    
    try:
        execute_sql(query)
        return {"view_proposal_id": view_proposal_id, "status": "created"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create view proposal: {str(e)}")


# ============================================================================
# Analyst Endpoints
# ============================================================================

@router.post("/{proposal_id}/review")
async def review_proposal(proposal_id: str, review: AnalystReview):
    """Analyst reviews a submitted proposal."""
    if review.decision not in ["ACCEPTED", "NEEDS_INFO", "REJECTED"]:
        raise HTTPException(status_code=400, detail="Decision must be ACCEPTED, NEEDS_INFO, or REJECTED")
    
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
    now = datetime.utcnow().isoformat()
    user_email = get_current_user_email()
    
    query = f"""
    UPDATE {table}
    SET proposal_status = '{review.decision}',
        analyst_reviewer_email = '{user_email}',
        analyst_decision_at = TIMESTAMP '{now}',
        analyst_notes = {f"'{review.notes.replace(chr(39), chr(39)+chr(39))}'" if review.notes else 'NULL'},
        updated_at = TIMESTAMP '{now}'
    WHERE proposal_id = '{proposal_id}'
    AND proposal_status = 'SUBMITTED'
    """
    
    try:
        execute_sql(query)
        
        log_reconciliation_event(
            proposal_id=proposal_id,
            metric_view_id=None,
            uc_measure_name=None,
            event_type=f"ANALYST_REVIEW_{review.decision}",
            event_detail={"notes": review.notes},
            actor_email=user_email
        )
        
        return {"status": "reviewed", "decision": review.decision}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Review failed: {str(e)}")


class AttachRequest(BaseModel):
    """Attach a proposal to a UC metric view."""
    uc_metric_view_id: str
    notes: Optional[str] = None


@router.post("/{proposal_id}/attach")
async def attach_proposal(proposal_id: str, attach: AttachRequest):
    """
    Attach a proposal to a UC metric view (without specifying measure).
    The metric view is linked with status LINKED_UNVERIFIED.
    """
    attachment_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    user_email = get_current_user_email()
    
    # Verify metric view exists
    views_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
    check_query = f"SELECT metric_view_id FROM {views_table} WHERE metric_view_id = '{attach.uc_metric_view_id}'"
    view_exists = query_delta(check_query)
    
    attachment_state = "LINKED_UNVERIFIED"
    
    # Insert or update attachment
    attachments_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_attachments"
    
    # Check if attachment already exists
    existing_query = f"SELECT proposal_id FROM {attachments_table} WHERE proposal_id = '{proposal_id}'"
    existing = query_delta(existing_query)
    
    if existing:
        # Update existing attachment
        query = f"""
        UPDATE {attachments_table}
        SET uc_metric_view_id = '{attach.uc_metric_view_id}',
            attachment_state = '{attachment_state}',
            linked_by = '{user_email}',
            linked_at = TIMESTAMP '{now}',
            updated_at = TIMESTAMP '{now}'
        WHERE proposal_id = '{proposal_id}'
        """
    else:
        # Create new attachment
        query = f"""
        INSERT INTO {attachments_table} (
            attachment_id, proposal_id, uc_metric_view_id,
            attachment_state, linked_by, linked_at,
            created_at, updated_at
        ) VALUES (
            '{attachment_id}', '{proposal_id}', '{attach.uc_metric_view_id}',
            '{attachment_state}', '{user_email}', TIMESTAMP '{now}',
            TIMESTAMP '{now}', TIMESTAMP '{now}'
        )
        """
    
    try:
        execute_sql(query)
        
        # Log event
        log_reconciliation_event(
            proposal_id=proposal_id,
            metric_view_id=attach.uc_metric_view_id,
            uc_measure_name=None,
            event_type="LINKED_TO_METRIC_VIEW",
            event_detail={"state": attachment_state, "view_exists": bool(view_exists)},
            actor_email=user_email
        )
        
        return {
            "status": "attached",
            "attachment_state": attachment_state,
            "uc_metric_view_id": attach.uc_metric_view_id,
            "message": "Metric view attached successfully"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Attachment failed: {str(e)}")


@router.post("/{proposal_id}/bind")
async def bind_proposal(proposal_id: str, binding: BindingCreate):
    """Bind a proposal to a physical UC metric view and measure (legacy)."""
    binding_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    user_email = get_current_user_email()
    
    # Check if measure exists in harvested data
    metrics_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metrics"
    check_query = f"""
    SELECT metric_id FROM {metrics_table}
    WHERE metric_view_id = '{binding.metric_view_id}'
    AND metric_name = '{binding.uc_measure_name}'
    """
    existing = query_delta(check_query)
    
    # Determine initial binding status
    binding_status = "BOUND_CONFIRMED" if existing else "BOUND_PENDING_HARVEST"
    
    # Insert binding
    binding_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_bindings"
    query = f"""
    INSERT INTO {binding_table} (
        binding_id, proposal_id, metric_view_id, uc_measure_name,
        binding_status, bound_by_email, bound_at, binding_notes,
        created_at, updated_at
    ) VALUES (
        '{binding_id}', '{proposal_id}', '{binding.metric_view_id}', '{binding.uc_measure_name}',
        '{binding_status}', '{user_email}', TIMESTAMP '{now}',
        {f"'{binding.notes.replace(chr(39), chr(39)+chr(39))}'" if binding.notes else 'NULL'},
        TIMESTAMP '{now}', TIMESTAMP '{now}'
    )
    """
    
    try:
        execute_sql(query)
        
        # Update proposal status if confirmed
        if binding_status == "BOUND_CONFIRMED":
            proposals_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
            update_query = f"""
            UPDATE {proposals_table}
            SET proposal_status = 'IMPLEMENTED',
                updated_at = TIMESTAMP '{now}'
            WHERE proposal_id = '{proposal_id}'
            AND proposal_status = 'ACCEPTED'
            """
            execute_sql(update_query)
        
        log_reconciliation_event(
            proposal_id=proposal_id,
            metric_view_id=binding.metric_view_id,
            uc_measure_name=binding.uc_measure_name,
            event_type="BIND_SET",
            event_detail={"status": binding_status},
            actor_email=user_email
        )
        
        return {
            "binding_id": binding_id,
            "status": binding_status,
            "message": "Binding confirmed - measure exists" if existing else "Binding set - awaiting harvest confirmation"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Binding failed: {str(e)}")


# ============================================================================
# Merged/Resolved View
# ============================================================================

@router.get("/{proposal_id}/resolved")
async def get_resolved_metric(proposal_id: str):
    """
    Get the merged view of a metric:
    - Logical proposal + attachment/binding + physical harvested metric + dependencies
    """
    # Get proposal
    proposal = await get_proposal(proposal_id)
    
    result = {
        "proposal": proposal,
        "binding": proposal.get("binding"),
        "attachment": proposal.get("attachment"),
        "physical": None,
        "dependencies": [],
        "dimensions": [],
        "joins": []
    }
    
    # Check attachment first, then binding (legacy)
    attachment = proposal.get("attachment")
    binding = proposal.get("binding")
    
    view_id = None
    measure_name = None
    
    if attachment and attachment.get("uc_metric_view_id"):
        view_id = attachment["uc_metric_view_id"]
    elif binding and binding.get("metric_view_id"):
        view_id = binding["metric_view_id"]
        measure_name = binding.get("uc_measure_name")
    
    # If we have a view_id, fetch physical data
    if view_id:
        # Get metric view
        view_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_registry"
        view_query = f"SELECT * FROM {view_table} WHERE metric_view_id = '{view_id}'"
        views = query_delta(view_query)
        
        if views:
            result["physical"] = views[0]
        
        # Get specific measure (if specified)
        if measure_name:
            metrics_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metrics"
            metric_query = f"""
            SELECT * FROM {metrics_table}
            WHERE metric_view_id = '{view_id}' AND metric_name = '{measure_name}'
            """
            metrics = query_delta(metric_query)
            if metrics:
                result["physical_measure"] = metrics[0]
        
        # Get all measures in the view
        metrics_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metrics"
        all_measures_query = f"SELECT * FROM {metrics_table} WHERE metric_view_id = '{view_id}'"
        result["measures"] = query_delta(all_measures_query)
        
        # Get dimensions
        dims_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_dimensions"
        dims_query = f"SELECT * FROM {dims_table} WHERE metric_view_id = '{view_id}'"
        result["dimensions"] = query_delta(dims_query)
        
        # Get joins
        joins_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_view_joins"
        joins_query = f"SELECT * FROM {joins_table} WHERE metric_view_id = '{view_id}'"
        result["joins"] = query_delta(joins_query)
        
        # Get dependencies
        deps_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_dependencies"
        deps_query = f"SELECT * FROM {deps_table} WHERE metric_id LIKE '{view_id}::%'"
        result["dependencies"] = query_delta(deps_query)
    
    return result


# ============================================================================
# Bindings Endpoints
# ============================================================================

@router.get("/bindings/by-view")
async def get_bindings_by_view(metric_view_id: str = Query(...)):
    """Get all bindings for a specific metric view."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_bindings"
    
    query = f"SELECT * FROM {table} WHERE metric_view_id = '{metric_view_id}'"
    return query_delta(query)


# ============================================================================
# Reconciliation
# ============================================================================

@router.post("/reconcile")
async def run_reconciliation():
    """
    Run reconciliation to match pending bindings with harvested metrics.
    This should be called after each harvest run.
    """
    bindings_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_bindings"
    metrics_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metrics"
    proposals_table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_proposals"
    
    now = datetime.utcnow().isoformat()
    
    # Get pending bindings
    pending_query = f"""
    SELECT b.*, p.proposal_status
    FROM {bindings_table} b
    JOIN {proposals_table} p ON b.proposal_id = p.proposal_id
    WHERE b.binding_status IN ('UNBOUND', 'BOUND_PENDING_HARVEST')
    """
    pending = query_delta(pending_query)
    
    confirmed = 0
    missing = 0
    
    for binding in pending:
        # Check if measure exists
        check_query = f"""
        SELECT metric_id FROM {metrics_table}
        WHERE metric_view_id = '{binding["metric_view_id"]}'
        AND metric_name = '{binding["uc_measure_name"]}'
        """
        exists = query_delta(check_query)
        
        if exists:
            # Confirm binding
            update_binding = f"""
            UPDATE {bindings_table}
            SET binding_status = 'BOUND_CONFIRMED',
                updated_at = TIMESTAMP '{now}'
            WHERE binding_id = '{binding["binding_id"]}'
            """
            execute_sql(update_binding)
            
            # Update proposal to IMPLEMENTED if ACCEPTED
            if binding.get("proposal_status") == "ACCEPTED":
                update_proposal = f"""
                UPDATE {proposals_table}
                SET proposal_status = 'IMPLEMENTED',
                    updated_at = TIMESTAMP '{now}'
                WHERE proposal_id = '{binding["proposal_id"]}'
                """
                execute_sql(update_proposal)
            
            log_reconciliation_event(
                proposal_id=binding["proposal_id"],
                metric_view_id=binding["metric_view_id"],
                uc_measure_name=binding["uc_measure_name"],
                event_type="HARVEST_CONFIRMED"
            )
            confirmed += 1
        else:
            log_reconciliation_event(
                proposal_id=binding["proposal_id"],
                metric_view_id=binding["metric_view_id"],
                uc_measure_name=binding["uc_measure_name"],
                event_type="HARVEST_MISSING"
            )
            missing += 1
    
    return {
        "status": "completed",
        "bindings_checked": len(pending),
        "confirmed": confirmed,
        "still_pending": missing
    }


@router.get("/reconciliation-events")
async def get_reconciliation_events(
    proposal_id: Optional[str] = None,
    limit: int = Query(100)
):
    """Get reconciliation event history."""
    table = f"{REGISTRY_CATALOG}.{REGISTRY_SCHEMA}.metric_reconciliation_events"
    
    where_clause = f"WHERE proposal_id = '{proposal_id}'" if proposal_id else ""
    
    query = f"""
    SELECT * FROM {table}
    {where_clause}
    ORDER BY event_at DESC
    LIMIT {limit}
    """
    
    return query_delta(query)
