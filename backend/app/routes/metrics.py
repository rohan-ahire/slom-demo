"""Metrics routes."""
import uuid
from datetime import datetime, timezone
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Depends, Query

from ..auth.jwt import get_current_active_user
from ..auth.rbac import require_permission, Permission, check_permission
from ..models.user import UserRole, TokenData
from ..models.metric import (
    Metric, MetricCreate, MetricUpdate, MetricStatus,
    MetricVersion, MetricVersionCreate
)
from ..models.activity import ActivityAction
from ..models.usage import UsageDaily, Impact
from ..db.lakebase import get_db

router = APIRouter()


def log_activity(
    actor_id: str,
    actor_name: str,
    action: ActivityAction,
    entity_type: str,
    entity_id: str,
    entity_name: str,
    summary: str,
    metadata: Optional[dict] = None
):
    """Log an activity event."""
    db = get_db()
    activity = {
        "id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc),
        "actor_id": actor_id,
        "actor_name": actor_name,
        "action": action.value,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "entity_name": entity_name,
        "summary": summary,
        "metadata": metadata
    }
    db.demo_insert("activity_logs", activity)


@router.get("")
async def list_metrics(
    status: Optional[str] = Query(None, description="Filter by status"),
    domain: Optional[str] = Query(None, description="Filter by domain"),
    q: Optional[str] = Query(None, description="Search query"),
    sort: Optional[str] = Query("updated_at", description="Sort field"),
    order: Optional[str] = Query("desc", description="Sort order"),
    current_user: TokenData = Depends(get_current_active_user)
):
    """List all metrics with optional filters."""
    db = get_db()
    
    # Build filters
    filters = {}
    if status:
        filters["status"] = status
    if domain:
        filters["domain"] = domain
    if q:
        filters["name__contains"] = q
    
    metrics = db.demo_query(
        "metrics",
        filters=filters if filters else None,
        sort_by=sort,
        sort_order=order
    )
    
    # Enrich with owner/steward names
    for metric in metrics:
        owner = db.demo_get("users", metric.get("owner", ""))
        steward = db.demo_get("users", metric.get("steward", ""))
        metric["owner_name"] = owner["name"] if owner else "Unknown"
        metric["steward_name"] = steward["name"] if steward else None
    
    return metrics


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_metric(
    metric: MetricCreate,
    current_user: TokenData = Depends(require_permission(Permission.CREATE_METRICS))
):
    """Create a new metric."""
    db = get_db()
    
    now = datetime.now(timezone.utc)
    metric_id = str(uuid.uuid4())
    
    # Get user info for activity log
    user = db.demo_get("users", current_user.user_id)
    user_name = user["name"] if user else current_user.email
    
    new_metric = {
        "id": metric_id,
        "name": metric.name,
        "domain": metric.domain,
        "status": MetricStatus.DRAFT.value,
        "description": metric.description,
        "definition_text": metric.definition_text,
        "logic_text": metric.logic_text,
        "owner": metric.owner or current_user.user_id,
        "steward": metric.steward,
        "version": 1,
        "created_at": now,
        "updated_at": now
    }
    
    db.demo_insert("metrics", new_metric)
    
    # Create initial version
    version = {
        "id": str(uuid.uuid4()),
        "metric_id": metric_id,
        "version": 1,
        "created_at": now,
        "created_by": current_user.user_id,
        "change_summary": "Initial version",
        "logic_text": metric.logic_text or "",
        "definition_text": metric.definition_text
    }
    db.demo_insert("metric_versions", version)
    
    # Log activity
    log_activity(
        actor_id=current_user.user_id,
        actor_name=user_name,
        action=ActivityAction.METRIC_CREATED,
        entity_type="metric",
        entity_id=metric_id,
        entity_name=metric.name,
        summary=f"Created metric: {metric.name}"
    )
    
    # Enrich response
    owner = db.demo_get("users", new_metric["owner"])
    new_metric["owner_name"] = owner["name"] if owner else "Unknown"
    new_metric["steward_name"] = None
    
    return new_metric


@router.get("/{metric_id}")
async def get_metric(
    metric_id: str,
    current_user: TokenData = Depends(get_current_active_user)
):
    """Get a single metric by ID."""
    db = get_db()
    
    metric = db.demo_get("metrics", metric_id)
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found"
        )
    
    # Enrich with owner/steward names
    owner = db.demo_get("users", metric.get("owner", ""))
    steward = db.demo_get("users", metric.get("steward", ""))
    metric["owner_name"] = owner["name"] if owner else "Unknown"
    metric["steward_name"] = steward["name"] if steward else None
    
    return metric


@router.put("/{metric_id}")
async def update_metric(
    metric_id: str,
    update: MetricUpdate,
    current_user: TokenData = Depends(require_permission(Permission.UPDATE_METRICS))
):
    """Update a metric."""
    db = get_db()
    
    metric = db.demo_get("metrics", metric_id)
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found"
        )
    
    # Check status change permissions
    if update.status:
        if update.status == MetricStatus.CERTIFIED:
            if not check_permission(current_user.role, Permission.CERTIFY_METRICS):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have permission to certify metrics"
                )
        elif update.status == MetricStatus.DEPRECATED:
            if not check_permission(current_user.role, Permission.DEPRECATE_METRICS):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have permission to deprecate metrics"
                )
    
    # Get user info
    user = db.demo_get("users", current_user.user_id)
    user_name = user["name"] if user else current_user.email
    
    # Apply updates
    updates = update.model_dump(exclude_unset=True)
    updates["updated_at"] = datetime.now(timezone.utc)
    
    # Handle status changes for activity log
    old_status = metric.get("status")
    new_status = updates.get("status")
    
    db.demo_update("metrics", metric_id, updates)
    updated_metric = db.demo_get("metrics", metric_id)
    
    # Log appropriate activity
    if new_status and new_status != old_status:
        if new_status == MetricStatus.CERTIFIED.value:
            log_activity(
                actor_id=current_user.user_id,
                actor_name=user_name,
                action=ActivityAction.METRIC_CERTIFIED,
                entity_type="metric",
                entity_id=metric_id,
                entity_name=metric["name"],
                summary=f"Certified metric: {metric['name']}"
            )
        elif new_status == MetricStatus.DEPRECATED.value:
            log_activity(
                actor_id=current_user.user_id,
                actor_name=user_name,
                action=ActivityAction.METRIC_DEPRECATED,
                entity_type="metric",
                entity_id=metric_id,
                entity_name=metric["name"],
                summary=f"Deprecated metric: {metric['name']}"
            )
    else:
        log_activity(
            actor_id=current_user.user_id,
            actor_name=user_name,
            action=ActivityAction.METRIC_UPDATED,
            entity_type="metric",
            entity_id=metric_id,
            entity_name=metric["name"],
            summary=f"Updated metric: {metric['name']}"
        )
    
    # Enrich response
    owner = db.demo_get("users", updated_metric.get("owner", ""))
    steward = db.demo_get("users", updated_metric.get("steward", ""))
    updated_metric["owner_name"] = owner["name"] if owner else "Unknown"
    updated_metric["steward_name"] = steward["name"] if steward else None
    
    return updated_metric


@router.get("/{metric_id}/versions")
async def list_metric_versions(
    metric_id: str,
    current_user: TokenData = Depends(get_current_active_user)
):
    """List all versions of a metric."""
    db = get_db()
    
    metric = db.demo_get("metrics", metric_id)
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found"
        )
    
    versions = db.demo_query(
        "metric_versions",
        filters={"metric_id": metric_id},
        sort_by="version",
        sort_order="desc"
    )
    
    # Enrich with creator names
    for version in versions:
        creator = db.demo_get("users", version.get("created_by", ""))
        version["created_by_name"] = creator["name"] if creator else "Unknown"
    
    return versions


@router.post("/{metric_id}/versions", status_code=status.HTTP_201_CREATED)
async def create_metric_version(
    metric_id: str,
    version_data: MetricVersionCreate,
    current_user: TokenData = Depends(require_permission(Permission.CREATE_VERSIONS))
):
    """Create a new version of a metric."""
    db = get_db()
    
    metric = db.demo_get("metrics", metric_id)
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found"
        )
    
    # Get user info
    user = db.demo_get("users", current_user.user_id)
    user_name = user["name"] if user else current_user.email
    
    now = datetime.now(timezone.utc)
    new_version_num = metric["version"] + 1
    
    # Create new version
    version = {
        "id": str(uuid.uuid4()),
        "metric_id": metric_id,
        "version": new_version_num,
        "created_at": now,
        "created_by": current_user.user_id,
        "change_summary": version_data.change_summary,
        "logic_text": version_data.logic_text,
        "definition_text": version_data.definition_text or metric.get("definition_text")
    }
    db.demo_insert("metric_versions", version)
    
    # Update metric with new version info
    db.demo_update("metrics", metric_id, {
        "version": new_version_num,
        "logic_text": version_data.logic_text,
        "definition_text": version_data.definition_text or metric.get("definition_text"),
        "updated_at": now
    })
    
    # Log activity
    log_activity(
        actor_id=current_user.user_id,
        actor_name=user_name,
        action=ActivityAction.VERSION_CREATED,
        entity_type="version",
        entity_id=version["id"],
        entity_name=metric["name"],
        summary=f"Created version {new_version_num} of {metric['name']}"
    )
    
    # Enrich response
    version["created_by_name"] = user_name
    
    return version


@router.get("/{metric_id}/usage")
async def get_metric_usage(
    metric_id: str,
    current_user: TokenData = Depends(get_current_active_user)
):
    """Get usage statistics for a metric."""
    db = get_db()
    
    metric = db.demo_get("metrics", metric_id)
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found"
        )
    
    usage = db.demo_query(
        "usage_daily",
        filters={"metric_id": metric_id},
        sort_by="date",
        sort_order="desc",
        limit=30
    )
    
    return usage


@router.get("/{metric_id}/impact")
async def get_metric_impact(
    metric_id: str,
    current_user: TokenData = Depends(get_current_active_user)
):
    """Get impact analysis for a metric."""
    db = get_db()
    
    metric = db.demo_get("metrics", metric_id)
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found"
        )
    
    impact = db.demo_get("impact", metric_id)
    
    if not impact:
        # Return empty impact
        return {
            "metric_id": metric_id,
            "dashboards": [],
            "pipelines": [],
            "queries_count": 0,
            "downstream_metrics": [],
            "last_analyzed": None
        }
    
    return impact
