"""Lakebase (Databricks SQL) client and connection management."""
import json
from typing import Optional, List, Dict, Any
from datetime import datetime, date
from contextlib import contextmanager

from ..config import settings


class LakebaseClient:
    """Client for Databricks Lakebase operations."""
    
    def __init__(self):
        self.catalog = settings.databricks_catalog
        self.schema = settings.databricks_schema
        self._connection = None
        self._demo_mode = settings.demo_mode
        
        # In-memory storage for demo mode
        self._demo_data: Dict[str, Dict[str, Any]] = {
            "users": {},
            "metrics": {},
            "metric_versions": {},
            "approvals": {},
            "approval_comments": {},
            "activity_logs": {},
            "usage_daily": {},
            "impact": {}
        }
    
    def _get_connection(self):
        """Get or create database connection."""
        if self._demo_mode:
            return None
            
        if self._connection is None:
            from databricks import sql
            self._connection = sql.connect(
                server_hostname=settings.databricks_host,
                http_path=settings.databricks_http_path,
                access_token=settings.databricks_token
            )
        return self._connection
    
    def _full_table_name(self, table: str) -> str:
        """Get fully qualified table name."""
        return f"{self.catalog}.{self.schema}.{table}"
    
    def execute(self, query: str, params: Optional[Dict] = None) -> List[Dict]:
        """Execute a query and return results."""
        if self._demo_mode:
            # Demo mode doesn't execute real queries
            return []
            
        conn = self._get_connection()
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            if cursor.description:
                columns = [col[0] for col in cursor.description]
                return [dict(zip(columns, row)) for row in cursor.fetchall()]
            return []
    
    def execute_many(self, query: str, params_list: List[Dict]) -> None:
        """Execute a query with multiple parameter sets."""
        if self._demo_mode:
            return
            
        conn = self._get_connection()
        with conn.cursor() as cursor:
            for params in params_list:
                cursor.execute(query, params)
    
    # Demo mode CRUD operations
    def demo_insert(self, table: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Insert record in demo mode."""
        if table not in self._demo_data:
            self._demo_data[table] = {}
        
        record_id = data.get("id")
        self._demo_data[table][record_id] = data
        return data
    
    def demo_get(self, table: str, record_id: str) -> Optional[Dict[str, Any]]:
        """Get record by ID in demo mode."""
        return self._demo_data.get(table, {}).get(record_id)
    
    def demo_get_all(self, table: str) -> List[Dict[str, Any]]:
        """Get all records from table in demo mode."""
        return list(self._demo_data.get(table, {}).values())
    
    def demo_update(self, table: str, record_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update record in demo mode."""
        if table in self._demo_data and record_id in self._demo_data[table]:
            self._demo_data[table][record_id].update(data)
            return self._demo_data[table][record_id]
        return None
    
    def demo_delete(self, table: str, record_id: str) -> bool:
        """Delete record in demo mode."""
        if table in self._demo_data and record_id in self._demo_data[table]:
            del self._demo_data[table][record_id]
            return True
        return False
    
    def demo_query(
        self, 
        table: str, 
        filters: Optional[Dict[str, Any]] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "asc",
        limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Query records with filters in demo mode."""
        records = self.demo_get_all(table)
        
        # Apply filters
        if filters:
            filtered = []
            for record in records:
                match = True
                for key, value in filters.items():
                    if key.endswith("__contains"):
                        actual_key = key.replace("__contains", "")
                        if value.lower() not in str(record.get(actual_key, "")).lower():
                            match = False
                            break
                    elif key.endswith("__in"):
                        actual_key = key.replace("__in", "")
                        if record.get(actual_key) not in value:
                            match = False
                            break
                    elif record.get(key) != value:
                        match = False
                        break
                if match:
                    filtered.append(record)
            records = filtered
        
        # Apply sorting
        if sort_by:
            reverse = sort_order.lower() == "desc"
            records = sorted(
                records, 
                key=lambda x: x.get(sort_by, ""), 
                reverse=reverse
            )
        
        # Apply limit
        if limit:
            records = records[:limit]
        
        return records
    
    def close(self):
        """Close database connection."""
        if self._connection:
            self._connection.close()
            self._connection = None


# Global client instance
_db_client: Optional[LakebaseClient] = None


def get_db() -> LakebaseClient:
    """Get the global database client."""
    global _db_client
    if _db_client is None:
        _db_client = LakebaseClient()
    return _db_client


def reset_db():
    """Reset the database client (for testing)."""
    global _db_client
    if _db_client:
        _db_client.close()
    _db_client = None
