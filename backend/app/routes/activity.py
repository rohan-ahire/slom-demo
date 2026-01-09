"""Activity log routes."""
from typing import Optional
from fastapi import APIRouter, Depends, Query

from ..auth.jwt import get_current_active_user
from ..models.user import TokenData
from ..db.lakebase import get_db

router = APIRouter()


@router.get("")
async def list_activities(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    entity_id: Optional[str] = Query(None, description="Filter by entity ID"),
    limit: int = Query(50, ge=1, le=200),
    current_user: TokenData = Depends(get_current_active_user)
):
    """List activity log entries."""
    db = get_db()
    
    filters = {}
    if entity_type:
        filters["entity_type"] = entity_type
    if entity_id:
        filters["entity_id"] = entity_id
    
    activities = db.demo_query(
        "activity_logs",
        filters=filters if filters else None,
        sort_by="ts",
        sort_order="desc",
        limit=limit
    )
    
    return activities
