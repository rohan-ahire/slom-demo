"""Approval request models."""
from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class ApprovalStatus(str, Enum):
    """Approval request status."""
    PENDING = "pending"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    REJECTED = "rejected"


class ApprovalComment(BaseModel):
    """Comment on approval request."""
    id: str
    approval_id: str
    author_id: str
    author_name: str
    content: str
    created_at: datetime


class ApprovalRequestCreate(BaseModel):
    """Approval request creation payload."""
    metric_id: str
    from_version: int
    to_version: int
    comments: Optional[str] = None


class ApprovalRequest(BaseModel):
    """Full approval request model."""
    id: str
    metric_id: str
    metric_name: str
    from_version: int
    to_version: int
    status: ApprovalStatus = ApprovalStatus.PENDING
    requested_by: str
    requested_by_name: str
    requested_at: datetime
    reviewed_by: Optional[str] = None
    reviewed_by_name: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    comments: List[ApprovalComment] = []
    old_logic: Optional[str] = None
    new_logic: Optional[str] = None

    class Config:
        from_attributes = True


class ApprovalAction(BaseModel):
    """Action on approval request."""
    comment: Optional[str] = Field(default=None, max_length=1000)
