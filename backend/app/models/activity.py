"""Activity log models."""
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel


class ActivityAction(str, Enum):
    """Activity action types."""
    METRIC_CREATED = "metric_created"
    METRIC_UPDATED = "metric_updated"
    METRIC_CERTIFIED = "metric_certified"
    METRIC_DEPRECATED = "metric_deprecated"
    VERSION_CREATED = "version_created"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_APPROVED = "approval_approved"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_CHANGES_REQUESTED = "approval_changes_requested"
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_ROLE_CHANGED = "user_role_changed"


class ActivityLog(BaseModel):
    """Activity log entry."""
    id: str
    ts: datetime
    actor_id: str
    actor_name: str
    action: ActivityAction
    entity_type: str  # metric, approval, user, version
    entity_id: str
    entity_name: Optional[str] = None
    summary: str
    metadata: Optional[dict] = None

    class Config:
        from_attributes = True
