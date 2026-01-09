"""Database migrations for Lakebase tables."""
from ..config import settings
from .lakebase import get_db


MIGRATIONS = [
    # Users table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.users (
        id STRING NOT NULL,
        email STRING NOT NULL,
        name STRING NOT NULL,
        password_hash STRING NOT NULL,
        role STRING NOT NULL DEFAULT 'viewer',
        domain STRING,
        is_active BOOLEAN DEFAULT true,
        created_at TIMESTAMP NOT NULL,
        updated_at TIMESTAMP NOT NULL,
        PRIMARY KEY (id)
    ) USING DELTA
    """,
    
    # Metrics table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.metrics (
        id STRING NOT NULL,
        name STRING NOT NULL,
        domain STRING NOT NULL,
        status STRING NOT NULL DEFAULT 'draft',
        description STRING,
        definition_text STRING,
        logic_text STRING,
        owner STRING NOT NULL,
        steward STRING,
        version INT NOT NULL DEFAULT 1,
        created_at TIMESTAMP NOT NULL,
        updated_at TIMESTAMP NOT NULL,
        PRIMARY KEY (id)
    ) USING DELTA
    """,
    
    # Metric versions table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.metric_versions (
        id STRING NOT NULL,
        metric_id STRING NOT NULL,
        version INT NOT NULL,
        created_at TIMESTAMP NOT NULL,
        created_by STRING NOT NULL,
        change_summary STRING NOT NULL,
        logic_text STRING NOT NULL,
        definition_text STRING,
        PRIMARY KEY (id)
    ) USING DELTA
    """,
    
    # Approvals table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.approvals (
        id STRING NOT NULL,
        metric_id STRING NOT NULL,
        from_version INT NOT NULL,
        to_version INT NOT NULL,
        status STRING NOT NULL DEFAULT 'pending',
        requested_by STRING NOT NULL,
        requested_at TIMESTAMP NOT NULL,
        reviewed_by STRING,
        reviewed_at TIMESTAMP,
        PRIMARY KEY (id)
    ) USING DELTA
    """,
    
    # Approval comments table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.approval_comments (
        id STRING NOT NULL,
        approval_id STRING NOT NULL,
        author_id STRING NOT NULL,
        content STRING NOT NULL,
        created_at TIMESTAMP NOT NULL,
        PRIMARY KEY (id)
    ) USING DELTA
    """,
    
    # Activity logs table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.activity_logs (
        id STRING NOT NULL,
        ts TIMESTAMP NOT NULL,
        actor_id STRING NOT NULL,
        action STRING NOT NULL,
        entity_type STRING NOT NULL,
        entity_id STRING NOT NULL,
        entity_name STRING,
        summary STRING NOT NULL,
        metadata STRING,
        PRIMARY KEY (id)
    ) USING DELTA
    """,
    
    # Usage daily table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.usage_daily (
        metric_id STRING NOT NULL,
        date DATE NOT NULL,
        count INT NOT NULL DEFAULT 0,
        unique_users INT,
        PRIMARY KEY (metric_id, date)
    ) USING DELTA
    """,
    
    # Impact table
    """
    CREATE TABLE IF NOT EXISTS {catalog}.{schema}.impact (
        metric_id STRING NOT NULL,
        dashboards STRING,
        pipelines STRING,
        queries_count INT NOT NULL DEFAULT 0,
        downstream_metrics STRING,
        last_analyzed TIMESTAMP,
        PRIMARY KEY (metric_id)
    ) USING DELTA
    """
]


def run_migrations():
    """Run all migrations to ensure tables exist."""
    db = get_db()
    
    if settings.demo_mode:
        print("Running in demo mode - skipping Lakebase migrations")
        return
    
    catalog = settings.databricks_catalog
    schema = settings.databricks_schema
    
    # Ensure catalog and schema exist
    db.execute(f"CREATE CATALOG IF NOT EXISTS {catalog}")
    db.execute(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
    
    # Run table migrations
    for migration in MIGRATIONS:
        query = migration.format(catalog=catalog, schema=schema)
        try:
            db.execute(query)
        except Exception as e:
            print(f"Migration warning: {e}")
    
    print(f"Migrations completed for {catalog}.{schema}")
