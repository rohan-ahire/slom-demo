# Databricks notebook source
# MAGIC %md
# MAGIC # SLOM Metric Proposals - Data Model DDL
# MAGIC 
# MAGIC This notebook creates the Delta tables for the logical metric proposal workflow:
# MAGIC - `slom.metric_proposals` - Logical definitions (system of record)
# MAGIC - `slom.metric_view_proposals` - Proposed new metric views
# MAGIC - `slom.metric_bindings` - Links between logical proposals and physical UC artifacts
# MAGIC - `slom.metric_reconciliation_events` - Audit trail for binding events

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

# Configuration
CATALOG = "users"
SCHEMA = "slom"

spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
spark.sql(f"USE SCHEMA {SCHEMA}")

print(f"✓ Using {CATALOG}.{SCHEMA}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Metric Proposals Table
# MAGIC 
# MAGIC Stores the logical business definition of a metric - the "what" and "why" before implementation.

# COMMAND ----------

spark.sql("""
CREATE TABLE IF NOT EXISTS metric_proposals (
    -- Primary key
    proposal_id STRING NOT NULL,
    
    -- Workflow status
    proposal_status STRING NOT NULL,  -- DRAFT|SUBMITTED|NEEDS_INFO|ACCEPTED|REJECTED|IMPLEMENTED
    lifecycle_state STRING NOT NULL,  -- Draft|Certified|Deprecated
    
    -- Logical definition
    metric_name_logical STRING NOT NULL,
    business_definition STRING,
    purpose STRING,
    unit_of_measure STRING,
    grain STRING,
    scope_notes STRING,
    expected_dimensions_json STRING,  -- JSON array of expected dimension names
    validation_notes STRING,
    
    -- Ownership
    domain STRING,
    owner_email STRING,
    created_by_email STRING NOT NULL,
    
    -- Timestamps
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    submitted_at TIMESTAMP,
    
    -- Analyst review
    analyst_reviewer_email STRING,
    analyst_decision_at TIMESTAMP,
    analyst_notes STRING,
    
    -- Constraints
    CONSTRAINT pk_metric_proposals PRIMARY KEY (proposal_id)
)
USING DELTA
COMMENT 'Logical metric definitions proposed by business users'
TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true'
)
""")

print("✓ Created metric_proposals table")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Metric View Proposals Table
# MAGIC 
# MAGIC Optional: Only populated when user proposes a new metric view (vs attaching to existing).

# COMMAND ----------

spark.sql("""
CREATE TABLE IF NOT EXISTS metric_view_proposals (
    -- Primary key
    view_proposal_id STRING NOT NULL,
    proposal_id STRING NOT NULL,  -- FK to metric_proposals
    
    -- Proposed implementation
    proposed_source_table STRING,
    proposed_joins_json STRING,      -- JSON array: [{name, source, on}]
    proposed_dimensions_json STRING, -- JSON array: [{name, expr}]
    proposed_measures_json STRING,   -- JSON array: [{name, expr}]
    
    -- Timestamps
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    
    -- Constraints
    CONSTRAINT pk_metric_view_proposals PRIMARY KEY (view_proposal_id)
)
USING DELTA
COMMENT 'Proposed new metric view specifications (before UC implementation)'
TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true'
)
""")

print("✓ Created metric_view_proposals table")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Metric Bindings Table
# MAGIC 
# MAGIC Links logical proposals to physical UC Metric Views + measures.

# COMMAND ----------

spark.sql("""
CREATE TABLE IF NOT EXISTS metric_bindings (
    -- Primary key
    binding_id STRING NOT NULL,
    proposal_id STRING NOT NULL,  -- FK to metric_proposals
    
    -- Physical binding
    metric_view_id STRING NOT NULL,  -- catalog.schema.view
    uc_measure_name STRING NOT NULL, -- measure name in YAML
    
    -- Status
    binding_status STRING NOT NULL,  -- UNBOUND|BOUND_PENDING_HARVEST|BOUND_CONFIRMED
    
    -- Audit
    bound_by_email STRING,
    bound_at TIMESTAMP,
    binding_notes STRING,
    
    -- Timestamps
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    
    -- Constraints
    CONSTRAINT pk_metric_bindings PRIMARY KEY (binding_id)
)
USING DELTA
COMMENT 'Links between logical metric proposals and physical UC artifacts'
TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true'
)
""")

print("✓ Created metric_bindings table")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Metric Attachments Table
# MAGIC 
# MAGIC Links logical proposals to physical UC Metric Views (without requiring measure).
# MAGIC Supports the operating model lifecycle: NOT_LINKED → LINKED_UNVERIFIED → VERIFIED → DRIFT_DETECTED

# COMMAND ----------

spark.sql("""
CREATE TABLE IF NOT EXISTS metric_attachments (
    -- Primary key
    attachment_id STRING NOT NULL,
    proposal_id STRING NOT NULL,  -- FK to metric_proposals
    
    -- Physical binding
    uc_metric_view_id STRING,  -- catalog.schema.view (nullable until linked)
    
    -- Attachment state lifecycle
    attachment_state STRING NOT NULL,  -- NOT_LINKED|CANDIDATE_DETECTED|LINKED_UNVERIFIED|VERIFIED|DRIFT_DETECTED
    
    -- Audit fields
    linked_by STRING,
    linked_at TIMESTAMP,
    verified_by STRING,
    verified_at TIMESTAMP,
    last_refreshed_at TIMESTAMP,
    
    -- Drift detection
    drift_summary STRING,  -- JSON with drift details
    linked_metric_view_version STRING,  -- hash or version of linked view
    
    -- Timestamps
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    
    -- Constraints
    CONSTRAINT pk_metric_attachments PRIMARY KEY (attachment_id)
)
USING DELTA
COMMENT 'Links between logical metric proposals and physical UC Metric Views'
TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true'
)
""")

print("✓ Created metric_attachments table")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Reconciliation Events Table
# MAGIC 
# MAGIC Audit trail for all binding and reconciliation events.

# COMMAND ----------

spark.sql("""
CREATE TABLE IF NOT EXISTS metric_reconciliation_events (
    -- Primary key
    event_id STRING NOT NULL,
    
    -- References
    proposal_id STRING,
    metric_view_id STRING,
    uc_measure_name STRING,
    
    -- Event details
    event_type STRING NOT NULL,  -- BIND_SET|HARVEST_CONFIRMED|HARVEST_MISSING|MISMATCH_DETECTED
    event_detail STRING,         -- JSON with additional context
    event_at TIMESTAMP NOT NULL,
    
    -- Actor
    actor_email STRING,
    
    -- Constraints
    CONSTRAINT pk_reconciliation_events PRIMARY KEY (event_id)
)
USING DELTA
COMMENT 'Audit trail for metric binding and reconciliation events'
TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true'
)
""")

print("✓ Created metric_reconciliation_events table")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verification

# COMMAND ----------

# Verify all tables exist
tables = spark.sql("SHOW TABLES").collect()
table_names = [t.tableName for t in tables]

expected = ['metric_proposals', 'metric_view_proposals', 'metric_bindings', 'metric_reconciliation_events']
for t in expected:
    status = "✓" if t in table_names else "✗"
    print(f"{status} {CATALOG}.{SCHEMA}.{t}")

print("\n✓ DDL setup complete!")
