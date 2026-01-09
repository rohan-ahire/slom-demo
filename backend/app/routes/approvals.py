"""Approvals routes."""
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Depends, Query

from ..auth.jwt import get_current_active_user
from ..auth.rbac import require_permission, Permission
from ..models.user import TokenData
from ..models.approval import (
    ApprovalRequest, ApprovalRequestCreate, ApprovalStatus, ApprovalAction
)
from ..models.activity import ActivityAction
from ..models.metric import MetricStatus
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
async def list_approvals(
    status: Optional[str] = Query(None, description="Filter by status"),
    current_user: TokenData = Depends(get_current_active_user)
):
    """List all approval requests."""
    db = get_db()
    
    filters = {}
    if status:
        filters["status"] = status
    
    approvals = db.demo_query(
        "approvals",
        filters=filters if filters else None,
        sort_by="requested_at",
        sort_order="desc"
    )
    
    # Enrich with metric info and user names
    enriched = []
    for approval in approvals:
        metric = db.demo_get("metrics", approval["metric_id"])
        requester = db.demo_get("users", approval["requested_by"])
        reviewer = db.demo_get("users", approval.get("reviewed_by", "")) if approval.get("reviewed_by") else None
        
        # Get versions for diff
        versions = db.demo_query(
            "metric_versions",
            filters={"metric_id": approval["metric_id"]}
        )
        old_version = next((v for v in versions if v["version"] == approval["from_version"]), None)
        new_version = next((v for v in versions if v["version"] == approval["to_version"]), None)
        
        # Get comments
        comments = db.demo_query(
            "approval_comments",
            filters={"approval_id": approval["id"]},
            sort_by="created_at",
            sort_order="asc"
        )
        
        # Enrich comments with author names
        for comment in comments:
            author = db.demo_get("users", comment.get("author_id", ""))
            comment["author_name"] = author["name"] if author else "Unknown"
        
        enriched.append({
            **approval,
            "metric_name": metric["name"] if metric else "Unknown",
            "requested_by_name": requester["name"] if requester else "Unknown",
            "reviewed_by_name": reviewer["name"] if reviewer else None,
            "old_logic": old_version["logic_text"] if old_version else None,
            "new_logic": new_version["logic_text"] if new_version else None,
            "comments": comments
        })
    
    return enriched


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_approval(
    approval_data: ApprovalRequestCreate,
    current_user: TokenData = Depends(require_permission(Permission.CREATE_APPROVALS))
):
    """Create a new approval request."""
    db = get_db()
    
    metric = db.demo_get("metrics", approval_data.metric_id)
    if not metric:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metric not found"
        )
    
    # Check for existing pending approval
    existing = db.demo_query("approvals", {
        "metric_id": approval_data.metric_id,
        "status": ApprovalStatus.PENDING.value
    })
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="There is already a pending approval request for this metric"
        )
    
    # Get user info
    user = db.demo_get("users", current_user.user_id)
    user_name = user["name"] if user else current_user.email
    
    now = datetime.now(timezone.utc)
    approval_id = str(uuid.uuid4())
    
    approval = {
        "id": approval_id,
        "metric_id": approval_data.metric_id,
        "from_version": approval_data.from_version,
        "to_version": approval_data.to_version,
        "status": ApprovalStatus.PENDING.value,
        "requested_by": current_user.user_id,
        "requested_at": now,
        "reviewed_by": None,
        "reviewed_at": None
    }
    db.demo_insert("approvals", approval)
    
    # Add initial comment if provided
    if approval_data.comments:
        comment = {
            "id": str(uuid.uuid4()),
            "approval_id": approval_id,
            "author_id": current_user.user_id,
            "content": approval_data.comments,
            "created_at": now
        }
        db.demo_insert("approval_comments", comment)
    
    # Log activity
    log_activity(
        actor_id=current_user.user_id,
        actor_name=user_name,
        action=ActivityAction.APPROVAL_REQUESTED,
        entity_type="approval",
        entity_id=approval_id,
        entity_name=metric["name"],
        summary=f"Requested certification for {metric['name']} (v{approval_data.from_version} → v{approval_data.to_version})"
    )
    
    # Enrich response
    approval["metric_name"] = metric["name"]
    approval["requested_by_name"] = user_name
    approval["reviewed_by_name"] = None
    approval["old_logic"] = None
    approval["new_logic"] = None
    approval["comments"] = []
    
    return approval


@router.get("/{approval_id}")
async def get_approval(
    approval_id: str,
    current_user: TokenData = Depends(get_current_active_user)
):
    """Get a single approval request."""
    db = get_db()
    
    approval = db.demo_get("approvals", approval_id)
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found"
        )
    
    # Enrich with metric info
    metric = db.demo_get("metrics", approval["metric_id"])
    requester = db.demo_get("users", approval["requested_by"])
    reviewer = db.demo_get("users", approval.get("reviewed_by", "")) if approval.get("reviewed_by") else None
    
    # Get versions for diff
    versions = db.demo_query(
        "metric_versions",
        filters={"metric_id": approval["metric_id"]}
    )
    old_version = next((v for v in versions if v["version"] == approval["from_version"]), None)
    new_version = next((v for v in versions if v["version"] == approval["to_version"]), None)
    
    # Get comments
    comments = db.demo_query(
        "approval_comments",
        filters={"approval_id": approval_id},
        sort_by="created_at",
        sort_order="asc"
    )
    
    for comment in comments:
        author = db.demo_get("users", comment.get("author_id", ""))
        comment["author_name"] = author["name"] if author else "Unknown"
    
    return {
        **approval,
        "metric_name": metric["name"] if metric else "Unknown",
        "requested_by_name": requester["name"] if requester else "Unknown",
        "reviewed_by_name": reviewer["name"] if reviewer else None,
        "old_logic": old_version["logic_text"] if old_version else None,
        "new_logic": new_version["logic_text"] if new_version else None,
        "comments": comments
    }


@router.post("/{approval_id}/approve")
async def approve_request(
    approval_id: str,
    action: ApprovalAction,
    current_user: TokenData = Depends(require_permission(Permission.APPROVE_REQUESTS))
):
    """Approve an approval request."""
    db = get_db()
    
    approval = db.demo_get("approvals", approval_id)
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found"
        )
    
    if approval["status"] != ApprovalStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot approve request with status: {approval['status']}"
        )
    
    # Get user info
    user = db.demo_get("users", current_user.user_id)
    user_name = user["name"] if user else current_user.email
    
    now = datetime.now(timezone.utc)
    
    # Update approval
    db.demo_update("approvals", approval_id, {
        "status": ApprovalStatus.APPROVED.value,
        "reviewed_by": current_user.user_id,
        "reviewed_at": now
    })
    
    # Add comment if provided
    if action.comment:
        comment = {
            "id": str(uuid.uuid4()),
            "approval_id": approval_id,
            "author_id": current_user.user_id,
            "content": action.comment,
            "created_at": now
        }
        db.demo_insert("approval_comments", comment)
    
    # Update metric status to certified
    metric = db.demo_get("metrics", approval["metric_id"])
    if metric:
        db.demo_update("metrics", approval["metric_id"], {
            "status": MetricStatus.CERTIFIED.value,
            "updated_at": now
        })
    
    # Log activity
    log_activity(
        actor_id=current_user.user_id,
        actor_name=user_name,
        action=ActivityAction.APPROVAL_APPROVED,
        entity_type="approval",
        entity_id=approval_id,
        entity_name=metric["name"] if metric else "Unknown",
        summary=f"Approved certification for {metric['name'] if metric else 'Unknown'}"
    )
    
    return {"message": "Approval request approved", "status": "approved"}


@router.post("/{approval_id}/request-changes")
async def request_changes(
    approval_id: str,
    action: ApprovalAction,
    current_user: TokenData = Depends(require_permission(Permission.APPROVE_REQUESTS))
):
    """Request changes on an approval request."""
    db = get_db()
    
    approval = db.demo_get("approvals", approval_id)
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found"
        )
    
    if approval["status"] != ApprovalStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot request changes on request with status: {approval['status']}"
        )
    
    # Get user info
    user = db.demo_get("users", current_user.user_id)
    user_name = user["name"] if user else current_user.email
    
    now = datetime.now(timezone.utc)
    
    # Update approval
    db.demo_update("approvals", approval_id, {
        "status": ApprovalStatus.CHANGES_REQUESTED.value,
        "reviewed_by": current_user.user_id,
        "reviewed_at": now
    })
    
    # Add comment (required for changes request)
    if action.comment:
        comment = {
            "id": str(uuid.uuid4()),
            "approval_id": approval_id,
            "author_id": current_user.user_id,
            "content": action.comment,
            "created_at": now
        }
        db.demo_insert("approval_comments", comment)
    
    # Get metric info for activity log
    metric = db.demo_get("metrics", approval["metric_id"])
    
    # Log activity
    log_activity(
        actor_id=current_user.user_id,
        actor_name=user_name,
        action=ActivityAction.APPROVAL_CHANGES_REQUESTED,
        entity_type="approval",
        entity_id=approval_id,
        entity_name=metric["name"] if metric else "Unknown",
        summary=f"Requested changes for {metric['name'] if metric else 'Unknown'}"
    )
    
    return {"message": "Changes requested", "status": "changes_requested"}


@router.post("/{approval_id}/reject")
async def reject_request(
    approval_id: str,
    action: ApprovalAction,
    current_user: TokenData = Depends(require_permission(Permission.APPROVE_REQUESTS))
):
    """Reject an approval request."""
    db = get_db()
    
    approval = db.demo_get("approvals", approval_id)
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found"
        )
    
    if approval["status"] != ApprovalStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot reject request with status: {approval['status']}"
        )
    
    # Get user info
    user = db.demo_get("users", current_user.user_id)
    user_name = user["name"] if user else current_user.email
    
    now = datetime.now(timezone.utc)
    
    # Update approval
    db.demo_update("approvals", approval_id, {
        "status": ApprovalStatus.REJECTED.value,
        "reviewed_by": current_user.user_id,
        "reviewed_at": now
    })
    
    # Add comment if provided
    if action.comment:
        comment = {
            "id": str(uuid.uuid4()),
            "approval_id": approval_id,
            "author_id": current_user.user_id,
            "content": action.comment,
            "created_at": now
        }
        db.demo_insert("approval_comments", comment)
    
    # Get metric info for activity log
    metric = db.demo_get("metrics", approval["metric_id"])
    
    # Log activity
    log_activity(
        actor_id=current_user.user_id,
        actor_name=user_name,
        action=ActivityAction.APPROVAL_REJECTED,
        entity_type="approval",
        entity_id=approval_id,
        entity_name=metric["name"] if metric else "Unknown",
        summary=f"Rejected certification for {metric['name'] if metric else 'Unknown'}"
    )
    
    return {"message": "Approval request rejected", "status": "rejected"}
