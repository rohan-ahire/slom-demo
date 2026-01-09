# Databricks notebook source
# MAGIC %md
# MAGIC # SLOM Metric Harvester
# MAGIC 
# MAGIC **Purpose:** Harvest Unity Catalog Metric Views, extract YAML definitions, and store them in Delta tables.
# MAGIC 
# MAGIC **Tables:**
# MAGIC - `slom.metric_registry` - Latest snapshot per metric view
# MAGIC - `slom.metric_versions` - Append-only version history  
# MAGIC - `slom.metric_harvest_runs` - Run audit/observability
# MAGIC 
# MAGIC **Schedule:** Run hourly or daily via Databricks Workflow

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

# Widget-based configuration for flexibility
dbutils.widgets.text("catalog_allowlist", "users", "Catalog Allowlist (comma-separated)")
dbutils.widgets.text("schema_allowlist", "*", "Schema Allowlist (* for all, or comma-separated)")
dbutils.widgets.text("schema_denylist", "", "Schema Denylist (comma-separated)")
dbutils.widgets.dropdown("exclude_system_schemas", "true", ["true", "false"], "Exclude System Schemas")
dbutils.widgets.text("target_catalog", "users", "Target Catalog for SLOM tables")
dbutils.widgets.text("target_schema", "slom", "Target Schema for SLOM tables")
dbutils.widgets.dropdown("dry_run", "false", ["true", "false"], "Dry Run (no writes)")

# COMMAND ----------

# Configuration
from dataclasses import dataclass
from typing import List, Optional, Set

@dataclass
class HarvesterConfig:
    """Configuration for the Metric Harvester"""
    
    # Catalogs to scan (comma-separated or list)
    catalog_allowlist: List[str]
    
    # Schemas to scan ("*" for all, or specific list)
    schema_allowlist: List[str]
    
    # Schemas to exclude
    schema_denylist: List[str]
    
    # Exclude system schemas like information_schema, __internal__
    exclude_system_schemas: bool
    
    # Target location for SLOM tables
    target_catalog: str
    target_schema: str
    
    # Dry run mode (no writes)
    dry_run: bool
    
    # System schemas to always exclude
    SYSTEM_SCHEMAS: Set[str] = None
    
    def __post_init__(self):
        self.SYSTEM_SCHEMAS = {
            "information_schema",
            "__internal__", 
            "default",
            "__databricks_internal"
        }
    
    @property
    def registry_table(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_registry"
    
    @property
    def versions_table(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_versions"
    
    @property
    def runs_table(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_harvest_runs"
    
    def should_scan_schema(self, schema_name: str) -> bool:
        """Check if a schema should be scanned based on allowlist/denylist"""
        schema_lower = schema_name.lower()
        
        # Check denylist first
        if schema_lower in [s.lower().strip() for s in self.schema_denylist]:
            return False
        
        # Check system schemas
        if self.exclude_system_schemas and schema_lower in self.SYSTEM_SCHEMAS:
            return False
        
        # Check allowlist
        if "*" in self.schema_allowlist:
            return True
        
        return schema_lower in [s.lower().strip() for s in self.schema_allowlist]


# Parse widget values into config
config = HarvesterConfig(
    catalog_allowlist=[c.strip() for c in dbutils.widgets.get("catalog_allowlist").split(",") if c.strip()],
    schema_allowlist=[s.strip() for s in dbutils.widgets.get("schema_allowlist").split(",") if s.strip()],
    schema_denylist=[s.strip() for s in dbutils.widgets.get("schema_denylist").split(",") if s.strip()],
    exclude_system_schemas=dbutils.widgets.get("exclude_system_schemas").lower() == "true",
    target_catalog=dbutils.widgets.get("target_catalog"),
    target_schema=dbutils.widgets.get("target_schema"),
    dry_run=dbutils.widgets.get("dry_run").lower() == "true"
)

print(f"Configuration:")
print(f"  Catalog allowlist: {config.catalog_allowlist}")
print(f"  Schema allowlist: {config.schema_allowlist}")
print(f"  Schema denylist: {config.schema_denylist}")
print(f"  Exclude system schemas: {config.exclude_system_schemas}")
print(f"  Target: {config.target_catalog}.{config.target_schema}")
print(f"  Dry run: {config.dry_run}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create SLOM Tables

# COMMAND ----------

def create_slom_tables(config: HarvesterConfig):
    """Create the SLOM schema and tables if they don't exist"""
    
    # Create schema
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {config.target_catalog}.{config.target_schema}")
    
    # Create metric_registry table
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.registry_table} (
        metric_id STRING COMMENT 'Stable ID: catalog.schema.view_name',
        catalog_name STRING COMMENT 'Unity Catalog name',
        schema_name STRING COMMENT 'Schema name',
        view_name STRING COMMENT 'View name',
        full_name STRING COMMENT 'Fully qualified name (same as metric_id)',
        table_type STRING COMMENT 'Table type (METRIC_VIEW)',
        yaml_definition STRING COMMENT 'Extracted YAML definition from View Text',
        definition_hash STRING COMMENT 'SHA256 hash of yaml_definition',
        yaml_spec_version STRING COMMENT 'Parsed version field from YAML if present',
        owner STRING COMMENT 'View owner from UC',
        steward STRING COMMENT 'Data steward (managed by app)',
        lifecycle_status STRING COMMENT 'Lifecycle: draft|certified|deprecated (managed by app)',
        certified_at TIMESTAMP COMMENT 'When metric was certified',
        deprecated_at TIMESTAMP COMMENT 'When metric was deprecated',
        source_table STRING COMMENT 'Source table referenced in YAML',
        created_time TIMESTAMP COMMENT 'When view was created in UC',
        last_harvested_at TIMESTAMP COMMENT 'Last time this metric was seen by harvester',
        created_at TIMESTAMP COMMENT 'When metric was first discovered by harvester',
        updated_at TIMESTAMP COMMENT 'When metric definition last changed'
    )
    USING DELTA
    COMMENT 'SLOM Metric Registry - Latest snapshot per metric view'
    TBLPROPERTIES (
        'delta.enableChangeDataFeed' = 'true',
        'delta.autoOptimize.optimizeWrite' = 'true'
    )
    """)
    
    # Create metric_versions table
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.versions_table} (
        metric_id STRING COMMENT 'Stable ID: catalog.schema.view_name',
        definition_hash STRING COMMENT 'SHA256 hash of yaml_definition',
        yaml_definition STRING COMMENT 'YAML definition for this version',
        detected_at TIMESTAMP COMMENT 'When this version was first detected',
        yaml_spec_version STRING COMMENT 'Parsed version field from YAML',
        change_type STRING COMMENT 'NEW or CHANGED',
        previous_hash STRING COMMENT 'Previous definition hash (null for NEW)'
    )
    USING DELTA
    COMMENT 'SLOM Metric Versions - Append-only version history'
    TBLPROPERTIES (
        'delta.autoOptimize.optimizeWrite' = 'true'
    )
    """)
    
    # Create harvest_runs table
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.runs_table} (
        run_id STRING COMMENT 'Unique run identifier',
        started_at TIMESTAMP COMMENT 'Run start time',
        finished_at TIMESTAMP COMMENT 'Run end time',
        duration_seconds DOUBLE COMMENT 'Run duration in seconds',
        catalogs_scanned BIGINT COMMENT 'Number of catalogs scanned',
        schemas_scanned BIGINT COMMENT 'Number of schemas scanned',
        metric_views_found BIGINT COMMENT 'Metric views found',
        new_metrics BIGINT COMMENT 'New metrics discovered',
        changed_metrics BIGINT COMMENT 'Existing metrics with changed definitions',
        unchanged_metrics BIGINT COMMENT 'Existing metrics with no changes',
        errors BIGINT COMMENT 'Number of errors encountered',
        status STRING COMMENT 'SUCCESS or FAILED',
        error_details STRING COMMENT 'Error details if failed',
        config_snapshot STRING COMMENT 'JSON snapshot of config used'
    )
    USING DELTA
    COMMENT 'SLOM Harvest Runs - Audit and observability'
    TBLPROPERTIES (
        'delta.autoOptimize.optimizeWrite' = 'true'
    )
    """)
    
    print(f"✓ Created/verified SLOM tables in {config.target_catalog}.{config.target_schema}")

# Create tables
create_slom_tables(config)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Core Harvesting Functions

# COMMAND ----------

import re
import hashlib
import uuid
import json
from datetime import datetime
from typing import Optional, Tuple, Dict, Any, List
from dataclasses import dataclass, field
from pyspark.sql import DataFrame, Row
from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType, TimestampType, BooleanType, LongType, DoubleType

# Explicit schemas to avoid type inference issues with None values
HARVEST_SCHEMA = StructType([
    StructField("metric_id", StringType(), False),
    StructField("catalog_name", StringType(), False),
    StructField("schema_name", StringType(), False),
    StructField("view_name", StringType(), False),
    StructField("full_name", StringType(), False),
    StructField("table_type", StringType(), True),
    StructField("yaml_definition", StringType(), True),
    StructField("definition_hash", StringType(), False),
    StructField("yaml_spec_version", StringType(), True),
    StructField("owner", StringType(), True),
    StructField("source_table", StringType(), True),
    StructField("created_time", TimestampType(), True),
    StructField("harvested_at", TimestampType(), False)
])

VERSION_SCHEMA = StructType([
    StructField("metric_id", StringType(), False),
    StructField("definition_hash", StringType(), False),
    StructField("yaml_definition", StringType(), True),
    StructField("detected_at", TimestampType(), False),
    StructField("yaml_spec_version", StringType(), True),
    StructField("change_type", StringType(), False),
    StructField("previous_hash", StringType(), True)
])

RUN_SCHEMA = StructType([
    StructField("run_id", StringType(), False),
    StructField("started_at", TimestampType(), True),
    StructField("finished_at", TimestampType(), True),
    StructField("duration_seconds", DoubleType(), True),
    StructField("catalogs_scanned", LongType(), True),
    StructField("schemas_scanned", LongType(), True),
    StructField("metric_views_found", LongType(), True),
    StructField("new_metrics", LongType(), True),
    StructField("changed_metrics", LongType(), True),
    StructField("unchanged_metrics", LongType(), True),
    StructField("errors", LongType(), True),
    StructField("status", StringType(), True),
    StructField("error_details", StringType(), True),
    StructField("config_snapshot", StringType(), True)
])

# Regex pattern for extracting version from YAML
SPEC_VERSION_PATTERN = re.compile(r"(?m)^\s*version\s*:\s*['\"]?([0-9.]+)['\"]?\s*$")
SOURCE_PATTERN = re.compile(r"(?m)^\s*source\s*:\s*([^\s#]+)")


def sha256_hash(text: str) -> str:
    """Compute SHA256 hash of a string"""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def parse_yaml_spec_version(yaml_text: str) -> Optional[str]:
    """Extract the version field from YAML if present"""
    if not yaml_text:
        return None
    match = SPEC_VERSION_PATTERN.search(yaml_text)
    return match.group(1) if match else None


def parse_source_table(yaml_text: str) -> Optional[str]:
    """Extract the source table from YAML if present"""
    if not yaml_text:
        return None
    match = SOURCE_PATTERN.search(yaml_text)
    return match.group(1) if match else None


@dataclass
class HarvestedMetric:
    """Represents a harvested metric view"""
    metric_id: str
    catalog_name: str
    schema_name: str
    view_name: str
    full_name: str
    table_type: str
    yaml_definition: Optional[str]
    definition_hash: str
    yaml_spec_version: Optional[str]
    owner: Optional[str]
    source_table: Optional[str]
    created_time: Optional[datetime]
    harvested_at: datetime


@dataclass
class HarvestStats:
    """Statistics for a harvest run"""
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    started_at: datetime = field(default_factory=datetime.utcnow)
    finished_at: Optional[datetime] = None
    catalogs_scanned: int = 0
    schemas_scanned: int = 0
    metric_views_found: int = 0
    new_metrics: int = 0
    changed_metrics: int = 0
    unchanged_metrics: int = 0
    errors: int = 0
    error_details: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "duration_seconds": (self.finished_at - self.started_at).total_seconds() if self.finished_at else None,
            "catalogs_scanned": self.catalogs_scanned,
            "schemas_scanned": self.schemas_scanned,
            "metric_views_found": self.metric_views_found,
            "new_metrics": self.new_metrics,
            "changed_metrics": self.changed_metrics,
            "unchanged_metrics": self.unchanged_metrics,
            "errors": self.errors,
            "status": "SUCCESS" if self.errors == 0 else "COMPLETED_WITH_ERRORS",
            "error_details": "; ".join(self.error_details[:10]) if self.error_details else None
        }

# COMMAND ----------

# MAGIC %md
# MAGIC ## Metric View Discovery using information_schema

# COMMAND ----------

def discover_metric_views_in_catalog(catalog: str, config: HarvesterConfig) -> List[Dict[str, Any]]:
    """
    Discover all METRIC_VIEW tables in a catalog using information_schema.
    
    Uses: SELECT * FROM {catalog}.information_schema.tables 
          WHERE table_type = 'METRIC_VIEW'
    """
    metric_views = []
    
    try:
        # Query information_schema for METRIC_VIEW type tables
        query = f"""
        SELECT 
            table_catalog,
            table_schema,
            table_name,
            table_type,
            table_owner,
            created
        FROM {catalog}.information_schema.tables 
        WHERE table_type = 'METRIC_VIEW'
        """
        
        result = spark.sql(query).collect()
        
        for row in result:
            schema_name = row["table_schema"]
            if config.should_scan_schema(schema_name):
                metric_views.append({
                    "catalog": row["table_catalog"],
                    "schema": schema_name,
                    "name": row["table_name"],
                    "table_type": row["table_type"],
                    "owner": row["table_owner"],
                    "created": row["created"]
                })
                
        print(f"   Found {len(metric_views)} METRIC_VIEWs in catalog '{catalog}'")
        
    except Exception as e:
        print(f"   Warning: Could not query information_schema for catalog '{catalog}': {e}")
    
    return metric_views


def get_metric_view_yaml(catalog: str, schema: str, view_name: str) -> Optional[str]:
    """
    Extract YAML definition from a metric view using DESCRIBE TABLE EXTENDED.
    
    The YAML is in the 'View Text' row of the extended description.
    """
    try:
        full_name = f"`{catalog}`.`{schema}`.`{view_name}`"
        result = spark.sql(f"DESCRIBE TABLE EXTENDED {full_name}").collect()
        
        # Find the 'View Text' row
        for row in result:
            col_name = row["col_name"]
            if col_name and col_name.strip() == "View Text":
                yaml_text = row["data_type"]
                if yaml_text:
                    # Clean up the YAML (remove surrounding quotes if present)
                    yaml_text = yaml_text.strip()
                    if yaml_text.startswith('"') and yaml_text.endswith('"'):
                        yaml_text = yaml_text[1:-1]
                    return yaml_text
        
        return None
        
    except Exception as e:
        print(f"      Warning: Could not describe {catalog}.{schema}.{view_name}: {e}")
        return None


def harvest_all_metric_views(config: HarvesterConfig) -> Tuple[List[HarvestedMetric], HarvestStats]:
    """Harvest all metric views from configured catalogs"""
    stats = HarvestStats()
    harvested_metrics = []
    now = datetime.utcnow()
    
    print(f"\n{'='*60}")
    print(f"Starting Metric Harvest Run: {stats.run_id}")
    print(f"Started at: {stats.started_at}")
    print(f"{'='*60}\n")
    
    schemas_seen = set()
    
    for catalog in config.catalog_allowlist:
        print(f"\n📁 Scanning catalog: {catalog}")
        stats.catalogs_scanned += 1
        
        try:
            # Discover all METRIC_VIEWs in this catalog
            metric_views = discover_metric_views_in_catalog(catalog, config)
            
            for mv in metric_views:
                catalog_name = mv["catalog"]
                schema_name = mv["schema"]
                view_name = mv["name"]
                
                schemas_seen.add(f"{catalog_name}.{schema_name}")
                metric_id = f"{catalog_name}.{schema_name}.{view_name}"
                
                try:
                    # Get the YAML definition using DESCRIBE TABLE EXTENDED
                    yaml_def = get_metric_view_yaml(catalog_name, schema_name, view_name)
                    
                    if yaml_def:
                        yaml_hash = sha256_hash(yaml_def)
                        spec_version = parse_yaml_spec_version(yaml_def)
                        source_table = parse_source_table(yaml_def)
                    else:
                        yaml_hash = sha256_hash("")
                        spec_version = None
                        source_table = None
                    
                    stats.metric_views_found += 1
                    
                    metric = HarvestedMetric(
                        metric_id=metric_id,
                        catalog_name=catalog_name,
                        schema_name=schema_name,
                        view_name=view_name,
                        full_name=metric_id,
                        table_type=mv["table_type"],
                        yaml_definition=yaml_def,
                        definition_hash=yaml_hash,
                        yaml_spec_version=spec_version,
                        owner=mv["owner"],
                        source_table=source_table,
                        created_time=mv["created"],
                        harvested_at=now
                    )
                    harvested_metrics.append(metric)
                    
                    print(f"   ✓ {metric_id}")
                    print(f"      Owner: {mv['owner']}")
                    print(f"      Version: {spec_version or 'not specified'}")
                    print(f"      Source: {source_table or 'not specified'}")
                    print(f"      Hash: {yaml_hash[:12]}...")
                    
                except Exception as e:
                    stats.errors += 1
                    error_msg = f"Error processing {metric_id}: {str(e)[:100]}"
                    stats.error_details.append(error_msg)
                    print(f"   ✗ {error_msg}")
                    
        except Exception as e:
            stats.errors += 1
            error_msg = f"Error scanning catalog {catalog}: {str(e)[:100]}"
            stats.error_details.append(error_msg)
            print(f"   ✗ {error_msg}")
    
    stats.schemas_scanned = len(schemas_seen)
    stats.finished_at = datetime.utcnow()
    
    print(f"\n{'='*60}")
    print(f"Harvest Discovery Complete")
    print(f"  Catalogs scanned: {stats.catalogs_scanned}")
    print(f"  Schemas scanned: {stats.schemas_scanned}")
    print(f"  Metric views found: {stats.metric_views_found}")
    print(f"  Errors: {stats.errors}")
    print(f"{'='*60}\n")
    
    return harvested_metrics, stats

# COMMAND ----------

# MAGIC %md
# MAGIC ## Upsert Logic (MERGE)

# COMMAND ----------

def upsert_metrics(
    harvested_metrics: List[HarvestedMetric], 
    config: HarvesterConfig,
    stats: HarvestStats
) -> HarvestStats:
    """
    Upsert harvested metrics into the registry table.
    - New metrics: Insert with lifecycle_status = 'draft'
    - Changed metrics: Update definition but preserve lifecycle_status
    - Unchanged metrics: Only update last_harvested_at
    """
    
    if not harvested_metrics:
        print("No metric views to upsert.")
        return stats
    
    now = datetime.utcnow()
    
    # Convert harvested metrics to DataFrame
    harvest_data = [
        {
            "metric_id": m.metric_id,
            "catalog_name": m.catalog_name,
            "schema_name": m.schema_name,
            "view_name": m.view_name,
            "full_name": m.full_name,
            "table_type": m.table_type,
            "yaml_definition": m.yaml_definition,
            "definition_hash": m.definition_hash,
            "yaml_spec_version": m.yaml_spec_version,
            "owner": m.owner,
            "source_table": m.source_table,
            "created_time": m.created_time,
            "harvested_at": m.harvested_at
        }
        for m in harvested_metrics
    ]
    
    harvest_df = spark.createDataFrame(harvest_data, schema=HARVEST_SCHEMA)
    harvest_df.createOrReplaceTempView("harvested_metrics")
    
    # Get existing metrics for comparison
    try:
        existing_df = spark.sql(f"SELECT metric_id, definition_hash FROM {config.registry_table}")
        existing_df.createOrReplaceTempView("existing_metrics")
        existing_hashes = {row["metric_id"]: row["definition_hash"] for row in existing_df.collect()}
    except Exception:
        existing_hashes = {}
    
    # Classify metrics: new, changed, unchanged
    new_metrics = []
    changed_metrics = []
    unchanged_metrics = []
    
    for m in harvested_metrics:
        if m.metric_id not in existing_hashes:
            new_metrics.append(m)
        elif existing_hashes[m.metric_id] != m.definition_hash:
            changed_metrics.append(m)
        else:
            unchanged_metrics.append(m)
    
    stats.new_metrics = len(new_metrics)
    stats.changed_metrics = len(changed_metrics)
    stats.unchanged_metrics = len(unchanged_metrics)
    
    print(f"\nClassification:")
    print(f"  🆕 New metrics: {stats.new_metrics}")
    print(f"  📝 Changed metrics: {stats.changed_metrics}")
    print(f"  ✓ Unchanged metrics: {stats.unchanged_metrics}")
    
    if config.dry_run:
        print("\n⚠️  [DRY RUN] Skipping database writes")
        print("\nMetrics that would be written:")
        for m in new_metrics:
            print(f"  NEW: {m.metric_id}")
        for m in changed_metrics:
            print(f"  CHANGED: {m.metric_id}")
        return stats
    
    # Perform MERGE operation
    merge_sql = f"""
    MERGE INTO {config.registry_table} AS target
    USING harvested_metrics AS source
    ON target.metric_id = source.metric_id
    
    WHEN MATCHED AND target.definition_hash != source.definition_hash THEN
        UPDATE SET
            target.yaml_definition = source.yaml_definition,
            target.definition_hash = source.definition_hash,
            target.yaml_spec_version = source.yaml_spec_version,
            target.owner = source.owner,
            target.source_table = source.source_table,
            target.last_harvested_at = source.harvested_at,
            target.updated_at = source.harvested_at
            -- Note: lifecycle_status, steward, certified_at, deprecated_at are PRESERVED
    
    WHEN MATCHED AND target.definition_hash = source.definition_hash THEN
        UPDATE SET
            target.last_harvested_at = source.harvested_at,
            target.owner = source.owner
            -- Only update last_harvested_at and owner for unchanged metrics
    
    WHEN NOT MATCHED THEN
        INSERT (
            metric_id, catalog_name, schema_name, view_name, full_name,
            table_type, yaml_definition, definition_hash,
            yaml_spec_version, owner, steward, lifecycle_status,
            certified_at, deprecated_at, source_table, created_time,
            last_harvested_at, created_at, updated_at
        )
        VALUES (
            source.metric_id, source.catalog_name, source.schema_name, source.view_name, source.full_name,
            source.table_type, source.yaml_definition, source.definition_hash,
            source.yaml_spec_version, source.owner, NULL, 'draft',
            NULL, NULL, source.source_table, source.created_time,
            source.harvested_at, source.harvested_at, source.harvested_at
        )
    """
    
    spark.sql(merge_sql)
    print(f"\n✓ MERGE completed for {len(harvested_metrics)} metrics")
    
    # Append version history for new and changed metrics
    version_records = []
    
    for m in new_metrics:
        version_records.append({
            "metric_id": m.metric_id,
            "definition_hash": m.definition_hash,
            "yaml_definition": m.yaml_definition,
            "detected_at": m.harvested_at,
            "yaml_spec_version": m.yaml_spec_version,
            "change_type": "NEW",
            "previous_hash": None
        })
    
    for m in changed_metrics:
        version_records.append({
            "metric_id": m.metric_id,
            "definition_hash": m.definition_hash,
            "yaml_definition": m.yaml_definition,
            "detected_at": m.harvested_at,
            "yaml_spec_version": m.yaml_spec_version,
            "change_type": "CHANGED",
            "previous_hash": existing_hashes.get(m.metric_id)
        })
    
    if version_records:
        version_df = spark.createDataFrame(version_records, schema=VERSION_SCHEMA)
        version_df.write.mode("append").saveAsTable(config.versions_table)
        print(f"✓ Appended {len(version_records)} version records")
    
    return stats

# COMMAND ----------

# MAGIC %md
# MAGIC ## Record Harvest Run

# COMMAND ----------

def record_harvest_run(stats: HarvestStats, config: HarvesterConfig):
    """Record the harvest run for observability"""
    
    if config.dry_run:
        print("\n⚠️  [DRY RUN] Skipping harvest run recording")
        return
    
    stats.finished_at = datetime.utcnow()
    
    # Create run data with proper types for DataFrame (not strings)
    run_data = {
        "run_id": stats.run_id,
        "started_at": stats.started_at,
        "finished_at": stats.finished_at,
        "duration_seconds": float((stats.finished_at - stats.started_at).total_seconds()) if stats.finished_at else None,
        "catalogs_scanned": int(stats.catalogs_scanned),
        "schemas_scanned": int(stats.schemas_scanned),
        "metric_views_found": int(stats.metric_views_found),
        "new_metrics": int(stats.new_metrics),
        "changed_metrics": int(stats.changed_metrics),
        "unchanged_metrics": int(stats.unchanged_metrics),
        "errors": int(stats.errors),
        "status": "SUCCESS" if stats.errors == 0 else "COMPLETED_WITH_ERRORS",
        "error_details": "; ".join(stats.error_details[:10]) if stats.error_details else None,
        "config_snapshot": json.dumps({
            "catalog_allowlist": config.catalog_allowlist,
            "schema_allowlist": config.schema_allowlist,
            "schema_denylist": config.schema_denylist,
            "exclude_system_schemas": config.exclude_system_schemas
        })
    }
    
    run_df = spark.createDataFrame([run_data], schema=RUN_SCHEMA)
    run_df.write.mode("append").saveAsTable(config.runs_table)
    
    print(f"\n✓ Recorded harvest run: {stats.run_id}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Main Execution

# COMMAND ----------

def run_harvest(config: HarvesterConfig) -> HarvestStats:
    """Main entry point for the harvester"""
    
    # Step 1: Discover and harvest all metric views
    harvested_metrics, stats = harvest_all_metric_views(config)
    
    # Step 2: Upsert into registry and append versions
    stats = upsert_metrics(harvested_metrics, config, stats)
    
    # Step 3: Record the harvest run
    record_harvest_run(stats, config)
    
    # Print summary
    print(f"\n{'='*60}")
    print(f"HARVEST RUN COMPLETE")
    print(f"{'='*60}")
    print(f"Run ID: {stats.run_id}")
    print(f"Duration: {(stats.finished_at - stats.started_at).total_seconds():.2f}s")
    print(f"Catalogs scanned: {stats.catalogs_scanned}")
    print(f"Schemas scanned: {stats.schemas_scanned}")
    print(f"Metric views found: {stats.metric_views_found}")
    print(f"  - New: {stats.new_metrics}")
    print(f"  - Changed: {stats.changed_metrics}")
    print(f"  - Unchanged: {stats.unchanged_metrics}")
    print(f"Errors: {stats.errors}")
    print(f"Status: {stats.to_dict()['status']}")
    if config.dry_run:
        print(f"\n⚠️  DRY RUN - No data was written")
    print(f"{'='*60}\n")
    
    return stats


# Execute the harvest
harvest_stats = run_harvest(config)

# COMMAND ----------

# MAGIC %md
# MAGIC ## View Results

# COMMAND ----------

# Display the current state of the registry (only if not dry run)
if not config.dry_run:
    print("Current Metric Registry:")
    display(spark.sql(f"SELECT * FROM {config.registry_table} ORDER BY updated_at DESC"))
else:
    print("Dry run mode - no data written to registry")

# COMMAND ----------

# Display recent version history (only if not dry run)
if not config.dry_run:
    print("Recent Version History:")
    display(spark.sql(f"SELECT * FROM {config.versions_table} ORDER BY detected_at DESC LIMIT 50"))
else:
    print("Dry run mode - no data written to versions")

# COMMAND ----------

# Display harvest run history (only if not dry run)
if not config.dry_run:
    print("Harvest Run History:")
    display(spark.sql(f"SELECT * FROM {config.runs_table} ORDER BY started_at DESC LIMIT 10"))
else:
    print("Dry run mode - no data written to harvest runs")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Return Status for Workflow

# COMMAND ----------

# Return stats for workflow orchestration
dbutils.notebook.exit(json.dumps(harvest_stats.to_dict()))
