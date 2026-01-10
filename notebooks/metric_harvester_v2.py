# Databricks notebook source
# MAGIC %md
# MAGIC # SLOM Metric Harvester v2
# MAGIC 
# MAGIC **Enhanced harvester that extracts and persists:**
# MAGIC - Metric Views (the view itself)
# MAGIC - Metrics/Measures (individual metrics within views)
# MAGIC - Dimensions (slicing dimensions)
# MAGIC - Joins (join definitions)
# MAGIC - Dependencies (lineage/provenance)
# MAGIC 
# MAGIC **No external libraries** - uses a custom minimal YAML parser.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

dbutils.widgets.text("catalog_allowlist", "users", "Catalog Allowlist")
dbutils.widgets.text("schema_allowlist", "rohan_ahire", "Schema Allowlist (* for all)")
dbutils.widgets.text("schema_denylist", "", "Schema Denylist")
dbutils.widgets.dropdown("exclude_system_schemas", "true", ["true", "false"], "Exclude System Schemas")
dbutils.widgets.text("target_catalog", "users", "Target Catalog for SLOM tables")
dbutils.widgets.text("target_schema", "slom", "Target Schema for SLOM tables")
dbutils.widgets.dropdown("dry_run", "false", ["true", "false"], "Dry Run")

# COMMAND ----------

from dataclasses import dataclass, field
from typing import List, Optional, Set, Dict, Any, Tuple
import re
import hashlib
import uuid
import json
from datetime import datetime

@dataclass
class HarvesterConfig:
    catalog_allowlist: List[str]
    schema_allowlist: List[str]
    schema_denylist: List[str]
    exclude_system_schemas: bool
    target_catalog: str
    target_schema: str
    dry_run: bool
    SYSTEM_SCHEMAS: Set[str] = field(default_factory=lambda: {
        "information_schema", "__internal__", "default", "__databricks_internal"
    })
    
    @property
    def metric_view_registry(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_view_registry"
    
    @property
    def metric_view_joins(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_view_joins"
    
    @property
    def metric_view_dimensions(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_view_dimensions"
    
    @property
    def metrics_table(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metrics"
    
    @property
    def metric_dependencies(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_dependencies"
    
    @property
    def metric_view_versions(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_view_versions"
    
    @property
    def metric_versions(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_versions"
    
    @property
    def harvest_runs(self) -> str:
        return f"{self.target_catalog}.{self.target_schema}.metric_harvest_runs_v2"
    
    def should_scan_schema(self, schema_name: str) -> bool:
        schema_lower = schema_name.lower()
        if schema_lower in [s.lower().strip() for s in self.schema_denylist if s]:
            return False
        if self.exclude_system_schemas and schema_lower in self.SYSTEM_SCHEMAS:
            return False
        if "*" in self.schema_allowlist:
            return True
        return schema_lower in [s.lower().strip() for s in self.schema_allowlist]


config = HarvesterConfig(
    catalog_allowlist=[c.strip() for c in dbutils.widgets.get("catalog_allowlist").split(",") if c.strip()],
    schema_allowlist=[s.strip() for s in dbutils.widgets.get("schema_allowlist").split(",") if s.strip()],
    schema_denylist=[s.strip() for s in dbutils.widgets.get("schema_denylist").split(",") if s.strip()],
    exclude_system_schemas=dbutils.widgets.get("exclude_system_schemas").lower() == "true",
    target_catalog=dbutils.widgets.get("target_catalog"),
    target_schema=dbutils.widgets.get("target_schema"),
    dry_run=dbutils.widgets.get("dry_run").lower() == "true"
)

print(f"Config: catalogs={config.catalog_allowlist}, schemas={config.schema_allowlist}, target={config.target_catalog}.{config.target_schema}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create Delta Tables (DDL)

# COMMAND ----------

def create_slom_tables_v2(config: HarvesterConfig):
    """Create all SLOM v2 tables."""
    
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {config.target_catalog}.{config.target_schema}")
    
    # 1. Metric View Registry (latest snapshot per metric view)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.metric_view_registry} (
        metric_view_id STRING COMMENT 'Stable ID: catalog.schema.view_name',
        catalog_name STRING,
        schema_name STRING,
        view_name STRING,
        full_name STRING,
        yaml_definition STRING COMMENT 'Full YAML definition',
        definition_hash STRING COMMENT 'SHA256 of yaml_definition',
        yaml_spec_version STRING COMMENT 'Version from YAML',
        source_table STRING COMMENT 'Base source table from YAML',
        owner STRING COMMENT 'Owner from UC',
        lifecycle_status STRING COMMENT 'draft|certified|deprecated',
        certification_state STRING DEFAULT 'NOT_ELIGIBLE' COMMENT 'NOT_ELIGIBLE, PARTIALLY_CERTIFIED, FULLY_CERTIFIED',
        certified_count INT DEFAULT 0 COMMENT 'Number of certified metrics',
        total_metric_count INT DEFAULT 0 COMMENT 'Total metrics in view',
        last_harvested_at TIMESTAMP,
        created_at TIMESTAMP,
        updated_at TIMESTAMP
    ) USING DELTA
    COMMENT 'SLOM Metric View Registry - Latest snapshot per metric view'
    """)
    
    # 2. Metric View Joins (one row per join)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.metric_view_joins} (
        metric_view_id STRING,
        join_name STRING,
        join_source STRING,
        join_condition STRING,
        join_type STRING,
        join_alias STRING,
        extracted_at TIMESTAMP
    ) USING DELTA
    COMMENT 'Joins defined in metric views'
    """)
    
    # 3. Metric View Dimensions (one row per dimension)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.metric_view_dimensions} (
        metric_view_id STRING,
        dimension_name STRING,
        dimension_expr STRING,
        dimension_description STRING,
        dimension_comment STRING COMMENT 'Comment from YAML',
        display_name STRING COMMENT 'Display name from YAML',
        synonyms_json STRING COMMENT 'JSON array of synonyms',
        referenced_join STRING COMMENT 'Join alias if dimension references a join',
        extracted_at TIMESTAMP
    ) USING DELTA
    COMMENT 'Dimensions defined in metric views'
    """)
    
    # 4. Metrics (one row per measure/metric)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.metrics_table} (
        metric_id STRING COMMENT 'metric_view_id::metric_name',
        metric_view_id STRING,
        metric_name STRING,
        metric_expr STRING,
        metric_description STRING,
        metric_comment STRING COMMENT 'Comment from YAML',
        display_name STRING COMMENT 'Display name from YAML',
        synonyms_json STRING COMMENT 'JSON array of synonyms',
        aggregation_type STRING COMMENT 'Inferred: SUM, COUNT, AVG, etc.',
        filter_spec STRING COMMENT 'Filter clause if present',
        window_spec STRING COMMENT 'Window specification as JSON',
        definition_hash STRING COMMENT 'Hash of metric_name + metric_expr',
        metric_origin STRING DEFAULT 'PHYSICAL_FIRST' COMMENT 'LOGICAL_FIRST or PHYSICAL_FIRST',
        logical_state STRING DEFAULT 'NOT_DEFINED' COMMENT 'NOT_DEFINED, DRAFT, PROPOSED, LOGIC_APPROVED, VALIDATED, CERTIFIED, DEPRECATED',
        physical_state STRING DEFAULT 'IMPLEMENTED' COMMENT 'NOT_LINKED, IMPLEMENTED, LINKED_UNVERIFIED, VERIFIED, DRIFT_DETECTED',
        extracted_at TIMESTAMP
    ) USING DELTA
    COMMENT 'Individual metrics/measures from metric views'
    """)
    
    # Add new columns to existing tables if they don't exist
    for col_name, col_type, default_val in [
        ("filter_spec", "STRING", None), 
        ("window_spec", "STRING", None), 
        ("metric_comment", "STRING", None), 
        ("display_name", "STRING", None), 
        ("synonyms_json", "STRING", None),
        ("metric_origin", "STRING", "'PHYSICAL_FIRST'"),
        ("logical_state", "STRING", "'NOT_DEFINED'"),
        ("physical_state", "STRING", "'IMPLEMENTED'")
    ]:
        try:
            spark.sql(f"ALTER TABLE {config.metrics_table} ADD COLUMNS ({col_name} {col_type})")
            if default_val:
                spark.sql(f"UPDATE {config.metrics_table} SET {col_name} = {default_val} WHERE {col_name} IS NULL")
        except:
            pass
    
    # Add new columns to dimensions table
    for col_name, col_type in [("dimension_comment", "STRING"), ("display_name", "STRING"), ("synonyms_json", "STRING")]:
        try:
            spark.sql(f"ALTER TABLE {config.metric_view_dimensions} ADD COLUMNS ({col_name} {col_type})")
        except:
            pass
    
    # Add new columns to metric_view_registry table (filter_spec, view_comment)
    for col_name, col_type in [("filter_spec", "STRING"), ("view_comment", "STRING")]:
        try:
            spark.sql(f"ALTER TABLE {config.metric_view_registry} ADD COLUMNS ({col_name} {col_type})")
        except:
            pass
    
    # 5. Metric Dependencies (lineage)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.metric_dependencies} (
        metric_id STRING,
        dependency_type STRING COMMENT 'TABLE|COLUMN|JOIN',
        dependency_value STRING COMMENT 'e.g., catalog.schema.table or table.column',
        resolved_from STRING COMMENT 'SOURCE|JOIN|DIMENSION|MEASURE_EXPR',
        extracted_at TIMESTAMP
    ) USING DELTA
    COMMENT 'Metric dependencies and lineage'
    """)
    
    # 6. Metric View Versions (append-only history)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.metric_view_versions} (
        metric_view_id STRING,
        definition_hash STRING,
        yaml_definition STRING,
        detected_at TIMESTAMP,
        change_type STRING COMMENT 'NEW|CHANGED'
    ) USING DELTA
    COMMENT 'Metric view version history'
    """)
    
    # 7. Metric Versions (append-only history)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.metric_versions} (
        metric_id STRING,
        metric_name STRING,
        metric_expr STRING,
        definition_hash STRING,
        detected_at TIMESTAMP,
        change_type STRING COMMENT 'NEW|CHANGED'
    ) USING DELTA
    COMMENT 'Individual metric version history'
    """)
    
    # 8. Harvest Runs v2 (audit)
    spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {config.harvest_runs} (
        run_id STRING,
        started_at TIMESTAMP,
        finished_at TIMESTAMP,
        duration_seconds DOUBLE,
        catalogs_scanned LONG,
        schemas_scanned LONG,
        metric_views_found LONG,
        metrics_extracted LONG,
        dimensions_extracted LONG,
        joins_extracted LONG,
        dependencies_extracted LONG,
        views_new LONG,
        views_changed LONG,
        metrics_new LONG,
        metrics_changed LONG,
        errors LONG,
        status STRING,
        error_details STRING,
        config_snapshot STRING
    ) USING DELTA
    COMMENT 'Harvest run audit log v2'
    """)
    
    print(f"✓ Created/verified SLOM v2 tables in {config.target_catalog}.{config.target_schema}")

create_slom_tables_v2(config)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Minimal YAML Parser (No External Libraries)

# COMMAND ----------

class MinimalYAMLParser:
    """
    A minimal YAML parser tailored for UC Metric Views.
    
    Supports:
    - Top-level keys: version, source, joins, dimensions, measures, filter, window
    - List entries with "-"
    - Nested key-value pairs under list entries
    - Indentation-based structure (2 spaces per level)
    
    Does NOT support:
    - Complex YAML features (anchors, aliases, multi-line strings with |/>)
    - Inline JSON/flow style
    """
    
    def __init__(self):
        self.indent_size = 2
    
    def parse(self, yaml_str: str) -> Dict[str, Any]:
        """Parse YAML string into a dictionary."""
        if not yaml_str:
            return {}
        
        lines = yaml_str.split('\n')
        result = {}
        
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            
            # Skip empty lines and comments
            if not stripped or stripped.startswith('#'):
                i += 1
                continue
            
            indent = len(line) - len(line.lstrip())
            
            # Top-level key
            if indent == 0 and ':' in stripped:
                key, value = self._parse_key_value(stripped)
                
                if value:
                    # Simple key-value at top level
                    result[key] = self._clean_value(value)
                else:
                    # Key with nested content (list or mapping)
                    nested_content, i = self._parse_nested(lines, i + 1, self.indent_size)
                    result[key] = nested_content
                    continue
            
            i += 1
        
        return result
    
    def _parse_key_value(self, line: str) -> Tuple[str, str]:
        """Parse 'key: value' or 'key:' from a line."""
        if ':' not in line:
            return self._clean_key(line.strip()), ''
        
        colon_idx = line.index(':')
        key = self._clean_key(line[:colon_idx].strip())
        value = line[colon_idx + 1:].strip()
        return key, value
    
    def _clean_key(self, key: str) -> str:
        """Remove quotes from a key."""
        if not key:
            return key
        if (key.startswith('"') and key.endswith('"')) or \
           (key.startswith("'") and key.endswith("'")):
            return key[1:-1]
        return key
    
    def _clean_value(self, value: str) -> str:
        """Remove quotes from a value."""
        if not value:
            return value
        if (value.startswith('"') and value.endswith('"')) or \
           (value.startswith("'") and value.endswith("'")):
            return value[1:-1]
        return value
    
    def _parse_nested(self, lines: List[str], start_idx: int, expected_indent: int) -> Tuple[Any, int]:
        """Parse nested content (list or mapping) starting at start_idx."""
        if start_idx >= len(lines):
            return [], start_idx
        
        # Peek at first non-empty line to determine if it's a list or mapping
        first_content_idx = start_idx
        while first_content_idx < len(lines):
            stripped = lines[first_content_idx].strip()
            if stripped and not stripped.startswith('#'):
                break
            first_content_idx += 1
        
        if first_content_idx >= len(lines):
            return [], start_idx
        
        first_line = lines[first_content_idx]
        first_stripped = first_line.strip()
        first_indent = len(first_line) - len(first_line.lstrip())
        
        if first_indent < expected_indent:
            # Content at lower indent level, return empty
            return [], start_idx
        
        if first_stripped.startswith('-'):
            # It's a list
            return self._parse_list(lines, start_idx, expected_indent)
        else:
            # It's a mapping
            return self._parse_mapping(lines, start_idx, expected_indent)
    
    def _parse_list(self, lines: List[str], start_idx: int, min_indent: int) -> Tuple[List[Any], int]:
        """Parse a YAML list."""
        result = []
        i = start_idx
        
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            
            if not stripped or stripped.startswith('#'):
                i += 1
                continue
            
            indent = len(line) - len(line.lstrip())
            
            if indent < min_indent:
                # Dedented, end of this list
                break
            
            if stripped.startswith('-'):
                # List item
                item_content = stripped[1:].strip()
                
                if ':' in item_content and not item_content.startswith('{'):
                    # Inline mapping on same line as dash: "- name: value"
                    item_dict = {}
                    key, value = self._parse_key_value(item_content)
                    item_dict[key] = self._clean_value(value)
                    
                    # Check for additional nested keys under this list item
                    nested_indent = indent + self.indent_size
                    nested_dict, i = self._parse_mapping(lines, i + 1, nested_indent)
                    item_dict.update(nested_dict)
                    result.append(item_dict)
                    continue
                elif item_content:
                    # Simple list item value
                    result.append(self._clean_value(item_content))
                else:
                    # Dash only, content on next lines
                    nested_indent = indent + self.indent_size
                    nested_content, i = self._parse_nested(lines, i + 1, nested_indent)
                    result.append(nested_content)
                    continue
            
            i += 1
        
        return result, i
    
    def _parse_mapping(self, lines: List[str], start_idx: int, min_indent: int) -> Tuple[Dict[str, Any], int]:
        """Parse a YAML mapping."""
        result = {}
        i = start_idx
        
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            
            if not stripped or stripped.startswith('#'):
                i += 1
                continue
            
            indent = len(line) - len(line.lstrip())
            
            if indent < min_indent:
                # Dedented, end of this mapping
                break
            
            if stripped.startswith('-'):
                # Hit a list item, end of this mapping
                break
            
            if ':' in stripped:
                key, value = self._parse_key_value(stripped)
                
                # Check for block scalar indicators: >, |, >-, |-, >+, |+
                if value in ('>', '|', '>-', '|-', '>+', '|+'):
                    # Multi-line string (folded or literal block scalar)
                    is_literal = value.startswith('|')  # literal preserves newlines
                    multiline_value, i = self._parse_multiline_string(lines, i + 1, indent + self.indent_size, is_literal)
                    result[key] = multiline_value
                    continue
                elif value:
                    result[key] = self._clean_value(value)
                else:
                    # Nested content
                    nested_content, i = self._parse_nested(lines, i + 1, indent + self.indent_size)
                    result[key] = nested_content
                    continue
            
            i += 1
        
        return result, i
    
    def _parse_multiline_string(self, lines: List[str], start_idx: int, min_indent: int, is_literal: bool = False) -> Tuple[str, int]:
        """
        Parse a multi-line string (folded > or literal | block scalar).
        
        - Literal (|): Preserves newlines
        - Folded (>): Joins lines with spaces
        """
        result_lines = []
        i = start_idx
        
        while i < len(lines):
            line = lines[i]
            
            # Empty line within block is allowed
            if not line.strip():
                result_lines.append('')
                i += 1
                continue
            
            indent = len(line) - len(line.lstrip())
            
            if indent < min_indent and line.strip():
                # Dedented non-empty line, end of block
                break
            
            # Add the content (strip the required indent)
            content = line[min_indent:] if len(line) > min_indent else line.strip()
            result_lines.append(content)
            i += 1
        
        # Remove trailing empty lines
        while result_lines and not result_lines[-1]:
            result_lines.pop()
        
        if is_literal:
            # Literal block: preserve newlines
            return '\n'.join(result_lines), i
        else:
            # Folded block: join with spaces
            return ' '.join(result_lines).strip(), i


# Create global parser instance
yaml_parser = MinimalYAMLParser()


def parse_metric_view_yaml(yaml_str: str) -> Dict[str, Any]:
    """Parse UC Metric View YAML into structured dict."""
    return yaml_parser.parse(yaml_str)

# COMMAND ----------

# MAGIC %md
# MAGIC ## YAML Parser Tests

# COMMAND ----------

def test_yaml_parser():
    """Test the minimal YAML parser with sample metric view YAML."""
    
    sample_yaml = """version: 0.1
source: users.rohan_ahire.fact_sales

joins:
  - name: dim_customer
    source: users.rohan_ahire.dim_customer
    on: source.customer_id = dim_customer.customer_id

dimensions:
  - name: customer_id
    expr: customer_id
  - name: location_id
    expr: location_id
  - name: sales_date
    expr: sales_date
  - name: customer_name
    expr: dim_customer.customer_name

measures:
  - name: sales_count
    expr: count(*)
  - name: sales_amount
    expr: sum(amount)
  - name: unique_customer_count
    expr: count(distinct customer_id)
"""

    parsed = parse_metric_view_yaml(sample_yaml)
    
    print("=" * 60)
    print("YAML Parser Test Results")
    print("=" * 60)
    
    # Test version
    assert parsed.get("version") == "0.1", f"Expected version 0.1, got {parsed.get('version')}"
    print(f"✓ version: {parsed['version']}")
    
    # Test source
    assert parsed.get("source") == "users.rohan_ahire.fact_sales", f"Unexpected source: {parsed.get('source')}"
    print(f"✓ source: {parsed['source']}")
    
    # Test joins
    joins = parsed.get("joins", [])
    assert len(joins) == 1, f"Expected 1 join, got {len(joins)}"
    assert joins[0]["name"] == "dim_customer"
    assert joins[0]["source"] == "users.rohan_ahire.dim_customer"
    assert "customer_id" in joins[0]["on"]
    print(f"✓ joins: {len(joins)} join(s) parsed")
    for j in joins:
        print(f"    - {j['name']}: {j['source']} ON {j['on']}")
    
    # Test dimensions
    dimensions = parsed.get("dimensions", [])
    assert len(dimensions) == 4, f"Expected 4 dimensions, got {len(dimensions)}"
    dim_names = [d["name"] for d in dimensions]
    assert "customer_id" in dim_names
    assert "customer_name" in dim_names
    print(f"✓ dimensions: {len(dimensions)} dimension(s) parsed")
    for d in dimensions:
        print(f"    - {d['name']}: {d['expr']}")
    
    # Test measures
    measures = parsed.get("measures", [])
    assert len(measures) == 3, f"Expected 3 measures, got {len(measures)}"
    measure_names = [m["name"] for m in measures]
    assert "sales_count" in measure_names
    assert "sales_amount" in measure_names
    print(f"✓ measures: {len(measures)} measure(s) parsed")
    for m in measures:
        print(f"    - {m['name']}: {m['expr']}")
    
    print("\n" + "=" * 60)
    print("All parser tests passed!")
    print("=" * 60)
    
    return parsed

# Run tests
test_result = test_yaml_parser()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Additional Parser Tests

# COMMAND ----------

def test_yaml_parser_edge_cases():
    """Test edge cases."""
    
    # Test with multiple joins
    multi_join_yaml = """version: 0.1
source: catalog.schema.fact_orders

joins:
  - name: dim_product
    source: catalog.schema.dim_product
    on: source.product_id = dim_product.product_id
  - name: dim_store
    source: catalog.schema.dim_store
    on: source.store_id = dim_store.store_id
    type: left

dimensions:
  - name: product_name
    expr: dim_product.product_name
  - name: store_name
    expr: dim_store.store_name

measures:
  - name: total_revenue
    expr: SUM(order_amount)
  - name: order_count
    expr: COUNT(*)
  - name: avg_order_value
    expr: AVG(order_amount)
"""

    parsed = parse_metric_view_yaml(multi_join_yaml)
    
    print("Multi-join test:")
    joins = parsed.get("joins", [])
    assert len(joins) == 2, f"Expected 2 joins, got {len(joins)}"
    print(f"✓ {len(joins)} joins parsed")
    
    # Check join types
    dim_store = next((j for j in joins if j["name"] == "dim_store"), None)
    assert dim_store is not None
    assert dim_store.get("type") == "left", f"Expected 'left' join type, got {dim_store.get('type')}"
    print(f"✓ join type 'left' parsed correctly")
    
    measures = parsed.get("measures", [])
    assert len(measures) == 3
    print(f"✓ {len(measures)} measures parsed")
    
    # Test with filter
    filter_yaml = """version: 0.1
source: db.schema.table

filter: status = 'active'

dimensions:
  - name: category
    expr: category

measures:
  - name: count
    expr: count(*)
"""
    
    parsed = parse_metric_view_yaml(filter_yaml)
    assert parsed.get("filter") == "status = 'active'"
    print(f"✓ filter parsed: {parsed.get('filter')}")
    
    print("\nAll edge case tests passed!")

test_yaml_parser_edge_cases()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Extraction Helpers

# COMMAND ----------

def sha256_hash(text: str) -> str:
    """Compute SHA256 hash."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def infer_aggregation_type(expr: str) -> Optional[str]:
    """Infer aggregation type from expression."""
    if not expr:
        return None
    
    expr_upper = expr.upper().strip()
    
    # Common aggregation patterns
    agg_patterns = [
        (r'^SUM\s*\(', 'SUM'),
        (r'^COUNT\s*\(', 'COUNT'),
        (r'^AVG\s*\(', 'AVG'),
        (r'^MIN\s*\(', 'MIN'),
        (r'^MAX\s*\(', 'MAX'),
        (r'^COUNT\s*\(\s*DISTINCT', 'COUNT_DISTINCT'),
        (r'^APPROX_COUNT_DISTINCT\s*\(', 'APPROX_COUNT_DISTINCT'),
        (r'^MEDIAN\s*\(', 'MEDIAN'),
        (r'^PERCENTILE', 'PERCENTILE'),
    ]
    
    for pattern, agg_type in agg_patterns:
        if re.match(pattern, expr_upper):
            return agg_type
    
    return None


def extract_column_references(expr: str) -> List[Tuple[str, str]]:
    """
    Extract column references from an expression.
    Returns list of (table_or_alias, column) tuples.
    Unqualified columns return ('', column_name).
    """
    if not expr:
        return []
    
    # Pattern for qualified column: table.column or alias.column
    qualified_pattern = r'\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\.\s*([a-zA-Z_][a-zA-Z0-9_]*)\b'
    
    # Pattern for unqualified columns (not preceded by dot, not a function call)
    # This is trickier - we look for identifiers that aren't function names
    
    results = []
    
    # Find qualified references
    for match in re.finditer(qualified_pattern, expr):
        table_alias = match.group(1).lower()
        column = match.group(2).lower()
        
        # Skip if it looks like a function (common SQL functions)
        sql_functions = {'count', 'sum', 'avg', 'min', 'max', 'distinct', 'case', 'when', 
                        'then', 'else', 'end', 'and', 'or', 'not', 'in', 'like', 'between',
                        'cast', 'coalesce', 'nullif', 'if', 'ifnull'}
        if table_alias not in sql_functions:
            results.append((table_alias, column))
    
    return results


def extract_tables_from_condition(condition: str) -> List[str]:
    """Extract table references from a join condition like 'a.col = b.col'."""
    if not condition:
        return []
    
    tables = set()
    # Match table.column patterns
    pattern = r'\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\.\s*[a-zA-Z_][a-zA-Z0-9_]*\b'
    for match in re.finditer(pattern, condition):
        table = match.group(1).lower()
        if table not in ('source',):  # 'source' is a keyword
            tables.add(table)
    return list(tables)


def infer_join_from_expr(expr: str, joins: List[Dict]) -> Optional[str]:
    """Determine which join a dimension/measure expression references."""
    if not expr or not joins:
        return None
    
    join_names = [j.get("name", "").lower() for j in joins]
    
    # Check if expr references any join alias
    for join_name in join_names:
        pattern = rf'\b{re.escape(join_name)}\s*\.'
        if re.search(pattern, expr.lower()):
            return join_name
    
    return None

# COMMAND ----------

# MAGIC %md
# MAGIC ## Data Classes for Extracted Components

# COMMAND ----------

@dataclass
class ExtractedMetricView:
    """Extracted metric view data."""
    metric_view_id: str
    catalog_name: str
    schema_name: str
    view_name: str
    full_name: str
    yaml_definition: str
    definition_hash: str
    yaml_spec_version: Optional[str]
    source_table: Optional[str]
    filter_spec: Optional[str]  # Global filter
    view_comment: Optional[str]  # View-level comment
    owner: Optional[str]
    harvested_at: datetime


@dataclass
class ExtractedJoin:
    """Extracted join definition."""
    metric_view_id: str
    join_name: str
    join_source: str
    join_condition: str
    join_type: str
    join_alias: Optional[str]
    extracted_at: datetime


@dataclass
class ExtractedDimension:
    """Extracted dimension definition."""
    metric_view_id: str
    dimension_name: str
    dimension_expr: str
    dimension_description: Optional[str]
    dimension_comment: Optional[str]
    display_name: Optional[str]
    synonyms_json: Optional[str]  # JSON array
    referenced_join: Optional[str]
    extracted_at: datetime


@dataclass
class ExtractedMetric:
    """Extracted metric/measure definition."""
    metric_id: str
    metric_view_id: str
    metric_name: str
    metric_expr: str
    metric_description: Optional[str]
    metric_comment: Optional[str]
    display_name: Optional[str]
    synonyms_json: Optional[str]  # JSON array
    aggregation_type: Optional[str]
    filter_spec: Optional[str]  # Filter clause if present
    window_spec: Optional[str]  # Window specification if present (JSON string)
    definition_hash: str
    extracted_at: datetime


@dataclass
class ExtractedDependency:
    """Extracted dependency/lineage."""
    metric_id: str
    dependency_type: str  # TABLE, COLUMN, JOIN
    dependency_value: str
    resolved_from: str  # SOURCE, JOIN, DIMENSION, MEASURE_EXPR
    extracted_at: datetime


@dataclass
class HarvestStats:
    """Harvest run statistics."""
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    started_at: datetime = field(default_factory=datetime.utcnow)
    finished_at: Optional[datetime] = None
    catalogs_scanned: int = 0
    schemas_scanned: int = 0
    metric_views_found: int = 0
    metrics_extracted: int = 0
    dimensions_extracted: int = 0
    joins_extracted: int = 0
    dependencies_extracted: int = 0
    views_new: int = 0
    views_changed: int = 0
    metrics_new: int = 0
    metrics_changed: int = 0
    errors: int = 0
    error_details: List[str] = field(default_factory=list)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Discovery and Extraction Logic

# COMMAND ----------

def discover_metric_views(catalog: str, config: HarvesterConfig) -> List[Dict[str, Any]]:
    """Discover all METRIC_VIEW tables in a catalog."""
    views = []
    
    try:
        query = f"""
        SELECT table_catalog, table_schema, table_name, table_type, table_owner, created
        FROM {catalog}.information_schema.tables 
        WHERE table_type = 'METRIC_VIEW'
        """
        result = spark.sql(query).collect()
        
        for row in result:
            if config.should_scan_schema(row["table_schema"]):
                views.append({
                    "catalog": row["table_catalog"],
                    "schema": row["table_schema"],
                    "name": row["table_name"],
                    "owner": row["table_owner"],
                    "created": row["created"]
                })
    except Exception as e:
        print(f"Error discovering views in {catalog}: {e}")
    
    return views


def get_view_yaml(catalog: str, schema: str, view: str) -> Optional[str]:
    """Get YAML definition from DESCRIBE TABLE EXTENDED."""
    try:
        full_name = f"`{catalog}`.`{schema}`.`{view}`"
        result = spark.sql(f"DESCRIBE TABLE EXTENDED {full_name}").collect()
        
        for row in result:
            if row["col_name"] and row["col_name"].strip() == "View Text":
                yaml_text = row["data_type"]
                if yaml_text:
                    yaml_text = yaml_text.strip()
                    if yaml_text.startswith('"') and yaml_text.endswith('"'):
                        yaml_text = yaml_text[1:-1]
                    return yaml_text
    except Exception as e:
        print(f"Error getting YAML for {catalog}.{schema}.{view}: {e}")
    
    return None


def extract_components(
    metric_view_id: str,
    yaml_str: str,
    owner: Optional[str],
    now: datetime
) -> Tuple[ExtractedMetricView, List[ExtractedJoin], List[ExtractedDimension], 
           List[ExtractedMetric], List[ExtractedDependency]]:
    """
    Extract all components from a metric view YAML.
    Returns: (view, joins, dimensions, metrics, dependencies)
    """
    
    parts = metric_view_id.split(".")
    catalog_name = parts[0] if len(parts) > 0 else ""
    schema_name = parts[1] if len(parts) > 1 else ""
    view_name = parts[2] if len(parts) > 2 else ""
    
    # Parse YAML
    parsed = parse_metric_view_yaml(yaml_str)
    
    # Extract filter (can be string or list)
    raw_filter = parsed.get("filter", "")
    if isinstance(raw_filter, list):
        filter_spec = " AND ".join(str(f) for f in raw_filter)
    else:
        filter_spec = str(raw_filter) if raw_filter else None
    
    # Extract view-level comment
    view_comment = parsed.get("comment", None)
    if isinstance(view_comment, str):
        view_comment = view_comment.strip()
    else:
        view_comment = None
    
    # Create metric view
    view = ExtractedMetricView(
        metric_view_id=metric_view_id,
        catalog_name=catalog_name,
        schema_name=schema_name,
        view_name=view_name,
        full_name=metric_view_id,
        yaml_definition=yaml_str,
        definition_hash=sha256_hash(yaml_str),
        yaml_spec_version=str(parsed.get("version", "")),
        source_table=parsed.get("source"),
        filter_spec=filter_spec,
        view_comment=view_comment,
        owner=owner,
        harvested_at=now
    )
    
    # Extract joins recursively (handles nested joins)
    joins_list = []
    
    def extract_joins_recursive(joins_array: List[Any], parent_join: str = None):
        """Recursively extract joins including nested joins."""
        if not isinstance(joins_array, list):
            return
        
        for j in joins_array:
            if not isinstance(j, dict):
                continue
            
            # Handle both "on:" (condition) and "using:" (column list) join syntax
            join_condition = j.get("on", "")
            
            # If no "on:", check for "using:" (column-based join)
            if not join_condition:
                using_cols = j.get("using", [])
                if isinstance(using_cols, list) and using_cols:
                    join_condition = f"USING ({', '.join(using_cols)})"
                elif isinstance(using_cols, str):
                    join_condition = f"USING ({using_cols})"
            
            join_name = j.get("name", "")
            full_join_name = f"{parent_join}.{join_name}" if parent_join else join_name
            
            joins_list.append(ExtractedJoin(
                metric_view_id=metric_view_id,
                join_name=full_join_name,
                join_source=j.get("source", ""),
                join_condition=join_condition,
                join_type=j.get("type", "inner"),
                join_alias=j.get("alias"),
                extracted_at=now
            ))
            
            # Process nested joins
            nested_joins = j.get("joins", [])
            if nested_joins:
                extract_joins_recursive(nested_joins, join_name)
    
    raw_joins = parsed.get("joins", [])
    extract_joins_recursive(raw_joins)
    
    # Extract dimensions
    dimensions_list = []
    raw_dims = parsed.get("dimensions", [])
    if isinstance(raw_dims, list):
        for d in raw_dims:
            if isinstance(d, dict):
                expr = d.get("expr", "")
                ref_join = infer_join_from_expr(expr, raw_joins)
                
                # Handle synonyms as JSON array
                synonyms = d.get("synonyms", [])
                synonyms_json = json.dumps(synonyms) if synonyms else None
                
                dimensions_list.append(ExtractedDimension(
                    metric_view_id=metric_view_id,
                    dimension_name=d.get("name", ""),
                    dimension_expr=expr,
                    dimension_description=d.get("description"),
                    dimension_comment=d.get("comment"),
                    display_name=d.get("display_name"),
                    synonyms_json=synonyms_json,
                    referenced_join=ref_join,
                    extracted_at=now
                ))
    
    # Extract metrics (measures)
    metrics_list = []
    raw_measures = parsed.get("measures", [])
    if isinstance(raw_measures, list):
        for m in raw_measures:
            if isinstance(m, dict):
                metric_name = m.get("name", "")
                metric_expr = m.get("expr", "")
                metric_id = f"{metric_view_id}::{metric_name}"
                
                # Extract filter spec
                filter_spec = m.get("filter")
                if isinstance(filter_spec, dict):
                    filter_spec = json.dumps(filter_spec)
                elif isinstance(filter_spec, list):
                    filter_spec = json.dumps(filter_spec)
                
                # Extract window spec
                window_spec = m.get("window")
                if window_spec:
                    if isinstance(window_spec, (dict, list)):
                        window_spec = json.dumps(window_spec)
                    else:
                        window_spec = str(window_spec)
                
                # Handle synonyms as JSON array
                synonyms = m.get("synonyms", [])
                synonyms_json = json.dumps(synonyms) if synonyms else None
                
                # Include window/filter in hash for change detection
                definition_hash = sha256_hash(f"{metric_name}|{metric_expr}|{filter_spec or ''}|{window_spec or ''}")
                
                metrics_list.append(ExtractedMetric(
                    metric_id=metric_id,
                    metric_view_id=metric_view_id,
                    metric_name=metric_name,
                    metric_expr=metric_expr,
                    metric_description=m.get("description"),
                    metric_comment=m.get("comment"),
                    display_name=m.get("display_name"),
                    synonyms_json=synonyms_json,
                    aggregation_type=infer_aggregation_type(metric_expr),
                    filter_spec=filter_spec,
                    window_spec=window_spec,
                    definition_hash=definition_hash,
                    extracted_at=now
                ))
    
    # Extract dependencies
    dependencies = []
    source_table = parsed.get("source")
    
    # Add source table as dependency for each metric
    for metric in metrics_list:
        if source_table:
            dependencies.append(ExtractedDependency(
                metric_id=metric.metric_id,
                dependency_type="TABLE",
                dependency_value=source_table,
                resolved_from="SOURCE",
                extracted_at=now
            ))
        
        # Add join tables as dependencies
        for join in joins_list:
            if join.join_source:
                dependencies.append(ExtractedDependency(
                    metric_id=metric.metric_id,
                    dependency_type="TABLE",
                    dependency_value=join.join_source,
                    resolved_from="JOIN",
                    extracted_at=now
                ))
            
            # Add join as a JOIN dependency
            dependencies.append(ExtractedDependency(
                metric_id=metric.metric_id,
                dependency_type="JOIN",
                dependency_value=f"{join.join_name}: {join.join_condition}",
                resolved_from="JOIN",
                extracted_at=now
            ))
        
        # Extract column references from metric expression
        col_refs = extract_column_references(metric.metric_expr)
        for table_alias, column in col_refs:
            if table_alias:
                dep_value = f"{table_alias}.{column}"
            else:
                dep_value = column
            dependencies.append(ExtractedDependency(
                metric_id=metric.metric_id,
                dependency_type="COLUMN",
                dependency_value=dep_value,
                resolved_from="MEASURE_EXPR",
                extracted_at=now
            ))
    
    return view, joins_list, dimensions_list, metrics_list, dependencies

# COMMAND ----------

# MAGIC %md
# MAGIC ## Main Harvester

# COMMAND ----------

from pyspark.sql.types import StructType, StructField, StringType, TimestampType, LongType, DoubleType

# Schemas for DataFrames
VIEW_SCHEMA = StructType([
    StructField("metric_view_id", StringType(), False),
    StructField("catalog_name", StringType(), True),
    StructField("schema_name", StringType(), True),
    StructField("view_name", StringType(), True),
    StructField("full_name", StringType(), True),
    StructField("yaml_definition", StringType(), True),
    StructField("definition_hash", StringType(), True),
    StructField("yaml_spec_version", StringType(), True),
    StructField("source_table", StringType(), True),
    StructField("filter_spec", StringType(), True),
    StructField("view_comment", StringType(), True),
    StructField("owner", StringType(), True),
    StructField("last_harvested_at", TimestampType(), True),
    StructField("created_at", TimestampType(), True),
    StructField("updated_at", TimestampType(), True)
])

JOIN_SCHEMA = StructType([
    StructField("metric_view_id", StringType(), False),
    StructField("join_name", StringType(), True),
    StructField("join_source", StringType(), True),
    StructField("join_condition", StringType(), True),
    StructField("join_type", StringType(), True),
    StructField("join_alias", StringType(), True),
    StructField("extracted_at", TimestampType(), True)
])

DIM_SCHEMA = StructType([
    StructField("metric_view_id", StringType(), False),
    StructField("dimension_name", StringType(), True),
    StructField("dimension_expr", StringType(), True),
    StructField("dimension_description", StringType(), True),
    StructField("dimension_comment", StringType(), True),
    StructField("display_name", StringType(), True),
    StructField("synonyms_json", StringType(), True),
    StructField("referenced_join", StringType(), True),
    StructField("extracted_at", TimestampType(), True)
])

METRIC_SCHEMA = StructType([
    StructField("metric_id", StringType(), False),
    StructField("metric_view_id", StringType(), True),
    StructField("metric_name", StringType(), True),
    StructField("metric_expr", StringType(), True),
    StructField("metric_description", StringType(), True),
    StructField("metric_comment", StringType(), True),
    StructField("display_name", StringType(), True),
    StructField("synonyms_json", StringType(), True),
    StructField("aggregation_type", StringType(), True),
    StructField("filter_spec", StringType(), True),
    StructField("window_spec", StringType(), True),
    StructField("definition_hash", StringType(), True),
    StructField("metric_origin", StringType(), True),
    StructField("logical_state", StringType(), True),
    StructField("physical_state", StringType(), True),
    StructField("extracted_at", TimestampType(), True)
])

DEP_SCHEMA = StructType([
    StructField("metric_id", StringType(), False),
    StructField("dependency_type", StringType(), True),
    StructField("dependency_value", StringType(), True),
    StructField("resolved_from", StringType(), True),
    StructField("extracted_at", TimestampType(), True)
])

VERSION_VIEW_SCHEMA = StructType([
    StructField("metric_view_id", StringType(), False),
    StructField("definition_hash", StringType(), True),
    StructField("yaml_definition", StringType(), True),
    StructField("detected_at", TimestampType(), True),
    StructField("change_type", StringType(), True)
])

VERSION_METRIC_SCHEMA = StructType([
    StructField("metric_id", StringType(), False),
    StructField("metric_name", StringType(), True),
    StructField("metric_expr", StringType(), True),
    StructField("definition_hash", StringType(), True),
    StructField("detected_at", TimestampType(), True),
    StructField("change_type", StringType(), True)
])

RUN_SCHEMA_V2 = StructType([
    StructField("run_id", StringType(), False),
    StructField("started_at", TimestampType(), True),
    StructField("finished_at", TimestampType(), True),
    StructField("duration_seconds", DoubleType(), True),
    StructField("catalogs_scanned", LongType(), True),
    StructField("schemas_scanned", LongType(), True),
    StructField("metric_views_found", LongType(), True),
    StructField("metrics_extracted", LongType(), True),
    StructField("dimensions_extracted", LongType(), True),
    StructField("joins_extracted", LongType(), True),
    StructField("dependencies_extracted", LongType(), True),
    StructField("views_new", LongType(), True),
    StructField("views_changed", LongType(), True),
    StructField("metrics_new", LongType(), True),
    StructField("metrics_changed", LongType(), True),
    StructField("errors", LongType(), True),
    StructField("status", StringType(), True),
    StructField("error_details", StringType(), True),
    StructField("config_snapshot", StringType(), True)
])

# COMMAND ----------

def run_harvest_v2(config: HarvesterConfig) -> HarvestStats:
    """Run the v2 harvester."""
    
    stats = HarvestStats()
    now = datetime.utcnow()
    
    print(f"\n{'='*60}")
    print(f"SLOM Harvester v2 - Run ID: {stats.run_id}")
    print(f"Started: {stats.started_at}")
    print(f"{'='*60}\n")
    
    all_views: List[ExtractedMetricView] = []
    all_joins: List[ExtractedJoin] = []
    all_dimensions: List[ExtractedDimension] = []
    all_metrics: List[ExtractedMetric] = []
    all_dependencies: List[ExtractedDependency] = []
    
    schemas_seen = set()
    
    # Discover and extract
    for catalog in config.catalog_allowlist:
        print(f"\n📁 Scanning catalog: {catalog}")
        stats.catalogs_scanned += 1
        
        views = discover_metric_views(catalog, config)
        print(f"   Found {len(views)} METRIC_VIEW(s)")
        
        for v in views:
            metric_view_id = f"{v['catalog']}.{v['schema']}.{v['name']}"
            schemas_seen.add(f"{v['catalog']}.{v['schema']}")
            
            try:
                yaml_str = get_view_yaml(v["catalog"], v["schema"], v["name"])
                
                if not yaml_str:
                    print(f"   ⚠ No YAML for {metric_view_id}")
                    continue
                
                stats.metric_views_found += 1
                
                # Extract all components
                view, joins, dims, metrics, deps = extract_components(
                    metric_view_id, yaml_str, v.get("owner"), now
                )
                
                all_views.append(view)
                all_joins.extend(joins)
                all_dimensions.extend(dims)
                all_metrics.extend(metrics)
                all_dependencies.extend(deps)
                
                stats.joins_extracted += len(joins)
                stats.dimensions_extracted += len(dims)
                stats.metrics_extracted += len(metrics)
                stats.dependencies_extracted += len(deps)
                
                print(f"   ✓ {metric_view_id}")
                print(f"      Joins: {len(joins)}, Dims: {len(dims)}, Metrics: {len(metrics)}, Deps: {len(deps)}")
                
            except Exception as e:
                stats.errors += 1
                stats.error_details.append(f"{metric_view_id}: {str(e)[:100]}")
                print(f"   ✗ {metric_view_id}: {e}")
    
    stats.schemas_scanned = len(schemas_seen)
    
    print(f"\n{'='*60}")
    print(f"Extraction Complete")
    print(f"  Views: {stats.metric_views_found}")
    print(f"  Metrics: {stats.metrics_extracted}")
    print(f"  Dimensions: {stats.dimensions_extracted}")
    print(f"  Joins: {stats.joins_extracted}")
    print(f"  Dependencies: {stats.dependencies_extracted}")
    print(f"{'='*60}\n")
    
    if config.dry_run:
        print("⚠️ DRY RUN - No data written")
        stats.finished_at = datetime.utcnow()
        return stats
    
    # Get existing hashes for change detection
    try:
        existing_views = {r["metric_view_id"]: r["definition_hash"] 
                        for r in spark.sql(f"SELECT metric_view_id, definition_hash FROM {config.metric_view_registry}").collect()}
    except:
        existing_views = {}
    
    try:
        existing_metrics = {r["metric_id"]: r["definition_hash"]
                          for r in spark.sql(f"SELECT metric_id, definition_hash FROM {config.metrics_table}").collect()}
    except:
        existing_metrics = {}
    
    # Track version changes
    view_versions = []
    metric_versions = []
    
    for v in all_views:
        if v.metric_view_id not in existing_views:
            stats.views_new += 1
            view_versions.append({
                "metric_view_id": v.metric_view_id,
                "definition_hash": v.definition_hash,
                "yaml_definition": v.yaml_definition,
                "detected_at": now,
                "change_type": "NEW"
            })
        elif existing_views[v.metric_view_id] != v.definition_hash:
            stats.views_changed += 1
            view_versions.append({
                "metric_view_id": v.metric_view_id,
                "definition_hash": v.definition_hash,
                "yaml_definition": v.yaml_definition,
                "detected_at": now,
                "change_type": "CHANGED"
            })
    
    for m in all_metrics:
        if m.metric_id not in existing_metrics:
            stats.metrics_new += 1
            metric_versions.append({
                "metric_id": m.metric_id,
                "metric_name": m.metric_name,
                "metric_expr": m.metric_expr,
                "definition_hash": m.definition_hash,
                "detected_at": now,
                "change_type": "NEW"
            })
        elif existing_metrics[m.metric_id] != m.definition_hash:
            stats.metrics_changed += 1
            metric_versions.append({
                "metric_id": m.metric_id,
                "metric_name": m.metric_name,
                "metric_expr": m.metric_expr,
                "definition_hash": m.definition_hash,
                "detected_at": now,
                "change_type": "CHANGED"
            })
    
    # Write data
    if all_views:
        view_data = [{
            "metric_view_id": v.metric_view_id,
            "catalog_name": v.catalog_name,
            "schema_name": v.schema_name,
            "view_name": v.view_name,
            "full_name": v.full_name,
            "yaml_definition": v.yaml_definition,
            "definition_hash": v.definition_hash,
            "yaml_spec_version": v.yaml_spec_version,
            "source_table": v.source_table,
            "filter_spec": v.filter_spec,
            "view_comment": v.view_comment,
            "owner": v.owner,
            "last_harvested_at": v.harvested_at,
            "created_at": v.harvested_at,
            "updated_at": v.harvested_at
        } for v in all_views]
        
        view_df = spark.createDataFrame(view_data, schema=VIEW_SCHEMA)
        view_df.createOrReplaceTempView("harvested_views")
        
        spark.sql(f"""
        MERGE INTO {config.metric_view_registry} AS target
        USING harvested_views AS source
        ON target.metric_view_id = source.metric_view_id
        WHEN MATCHED THEN UPDATE SET
            target.yaml_definition = source.yaml_definition,
            target.definition_hash = source.definition_hash,
            target.yaml_spec_version = source.yaml_spec_version,
            target.source_table = source.source_table,
            target.filter_spec = source.filter_spec,
            target.view_comment = source.view_comment,
            target.owner = source.owner,
            target.last_harvested_at = source.last_harvested_at,
            target.updated_at = source.updated_at
        WHEN NOT MATCHED THEN INSERT (
            metric_view_id, catalog_name, schema_name, view_name, full_name,
            yaml_definition, definition_hash, yaml_spec_version, source_table,
            filter_spec, view_comment, owner, lifecycle_status, last_harvested_at, created_at, updated_at
        ) VALUES (
            source.metric_view_id, source.catalog_name, source.schema_name, source.view_name, source.full_name,
            source.yaml_definition, source.definition_hash, source.yaml_spec_version, source.source_table,
            source.filter_spec, source.view_comment, source.owner, 'draft', source.last_harvested_at, source.created_at, source.updated_at
        )
        """)
        print(f"✓ Upserted {len(all_views)} metric views")
    
    # For joins/dimensions/metrics/dependencies, delete and replace for each view
    if all_views:
        view_ids = [v.metric_view_id for v in all_views]
        view_ids_str = ",".join([f"'{vid}'" for vid in view_ids])
        
        # Delete existing for these views
        spark.sql(f"DELETE FROM {config.metric_view_joins} WHERE metric_view_id IN ({view_ids_str})")
        spark.sql(f"DELETE FROM {config.metric_view_dimensions} WHERE metric_view_id IN ({view_ids_str})")
        
        metric_ids = [m.metric_id for m in all_metrics]
        if metric_ids:
            metric_ids_str = ",".join([f"'{mid}'" for mid in metric_ids])
            spark.sql(f"DELETE FROM {config.metrics_table} WHERE metric_id IN ({metric_ids_str})")
            spark.sql(f"DELETE FROM {config.metric_dependencies} WHERE metric_id IN ({metric_ids_str})")
    
    # Insert joins
    if all_joins:
        join_data = [{
            "metric_view_id": j.metric_view_id,
            "join_name": j.join_name,
            "join_source": j.join_source,
            "join_condition": j.join_condition,
            "join_type": j.join_type,
            "join_alias": j.join_alias,
            "extracted_at": j.extracted_at
        } for j in all_joins]
        spark.createDataFrame(join_data, schema=JOIN_SCHEMA).write.mode("append").saveAsTable(config.metric_view_joins)
        print(f"✓ Inserted {len(all_joins)} joins")
    
    # Insert dimensions
    if all_dimensions:
        dim_data = [{
            "metric_view_id": d.metric_view_id,
            "dimension_name": d.dimension_name,
            "dimension_expr": d.dimension_expr,
            "dimension_description": d.dimension_description,
            "dimension_comment": d.dimension_comment,
            "display_name": d.display_name,
            "synonyms_json": d.synonyms_json,
            "referenced_join": d.referenced_join,
            "extracted_at": d.extracted_at
        } for d in all_dimensions]
        spark.createDataFrame(dim_data, schema=DIM_SCHEMA).write.mode("append").saveAsTable(config.metric_view_dimensions)
        print(f"✓ Inserted {len(all_dimensions)} dimensions")
    
    # Insert metrics - PHYSICAL_FIRST origin since they come from UC harvesting
    if all_metrics:
        metric_data = [{
            "metric_id": m.metric_id,
            "metric_view_id": m.metric_view_id,
            "metric_name": m.metric_name,
            "metric_expr": m.metric_expr,
            "metric_description": m.metric_description,
            "metric_comment": m.metric_comment,
            "display_name": m.display_name,
            "synonyms_json": m.synonyms_json,
            "aggregation_type": m.aggregation_type,
            "filter_spec": m.filter_spec,
            "window_spec": m.window_spec,
            "definition_hash": m.definition_hash,
            "metric_origin": "PHYSICAL_FIRST",  # Harvested from UC
            "logical_state": "NOT_DEFINED",     # No logical definition yet
            "physical_state": "IMPLEMENTED",    # Already exists in UC
            "extracted_at": m.extracted_at
        } for m in all_metrics]
        spark.createDataFrame(metric_data, schema=METRIC_SCHEMA).write.mode("append").saveAsTable(config.metrics_table)
        print(f"✓ Inserted {len(all_metrics)} PHYSICAL_FIRST metrics")
    
    # Insert dependencies
    if all_dependencies:
        dep_data = [{
            "metric_id": d.metric_id,
            "dependency_type": d.dependency_type,
            "dependency_value": d.dependency_value,
            "resolved_from": d.resolved_from,
            "extracted_at": d.extracted_at
        } for d in all_dependencies]
        spark.createDataFrame(dep_data, schema=DEP_SCHEMA).write.mode("append").saveAsTable(config.metric_dependencies)
        print(f"✓ Inserted {len(all_dependencies)} dependencies")
    
    # Append version history
    if view_versions:
        spark.createDataFrame(view_versions, schema=VERSION_VIEW_SCHEMA).write.mode("append").saveAsTable(config.metric_view_versions)
        print(f"✓ Appended {len(view_versions)} view version records")
    
    if metric_versions:
        spark.createDataFrame(metric_versions, schema=VERSION_METRIC_SCHEMA).write.mode("append").saveAsTable(config.metric_versions)
        print(f"✓ Appended {len(metric_versions)} metric version records")
    
    # Record harvest run
    stats.finished_at = datetime.utcnow()
    run_data = [{
        "run_id": stats.run_id,
        "started_at": stats.started_at,
        "finished_at": stats.finished_at,
        "duration_seconds": float((stats.finished_at - stats.started_at).total_seconds()),
        "catalogs_scanned": int(stats.catalogs_scanned),
        "schemas_scanned": int(stats.schemas_scanned),
        "metric_views_found": int(stats.metric_views_found),
        "metrics_extracted": int(stats.metrics_extracted),
        "dimensions_extracted": int(stats.dimensions_extracted),
        "joins_extracted": int(stats.joins_extracted),
        "dependencies_extracted": int(stats.dependencies_extracted),
        "views_new": int(stats.views_new),
        "views_changed": int(stats.views_changed),
        "metrics_new": int(stats.metrics_new),
        "metrics_changed": int(stats.metrics_changed),
        "errors": int(stats.errors),
        "status": "SUCCESS" if stats.errors == 0 else "COMPLETED_WITH_ERRORS",
        "error_details": "; ".join(stats.error_details[:10]) if stats.error_details else None,
        "config_snapshot": json.dumps({
            "catalog_allowlist": config.catalog_allowlist,
            "schema_allowlist": config.schema_allowlist
        })
    }]
    spark.createDataFrame(run_data, schema=RUN_SCHEMA_V2).write.mode("append").saveAsTable(config.harvest_runs)
    
    print(f"\n{'='*60}")
    print(f"HARVEST COMPLETE")
    print(f"{'='*60}")
    print(f"Run ID: {stats.run_id}")
    print(f"Duration: {(stats.finished_at - stats.started_at).total_seconds():.2f}s")
    print(f"Views: {stats.metric_views_found} (new: {stats.views_new}, changed: {stats.views_changed})")
    print(f"Metrics: {stats.metrics_extracted} (new: {stats.metrics_new}, changed: {stats.metrics_changed})")
    print(f"Dimensions: {stats.dimensions_extracted}")
    print(f"Joins: {stats.joins_extracted}")
    print(f"Dependencies: {stats.dependencies_extracted}")
    print(f"Errors: {stats.errors}")
    print(f"{'='*60}\n")
    
    return stats

# COMMAND ----------

# MAGIC %md
# MAGIC ## Execute Harvest

# COMMAND ----------

try:
    harvest_stats = run_harvest_v2(config)
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()
    raise e

# COMMAND ----------

# MAGIC %md
# MAGIC ## View Results

# COMMAND ----------

print("Metric View Registry:")
display(spark.sql(f"SELECT * FROM {config.metric_view_registry}"))

# COMMAND ----------

print("Metrics (Measures):")
display(spark.sql(f"SELECT * FROM {config.metrics_table}"))

# COMMAND ----------

print("Dimensions:")
display(spark.sql(f"SELECT * FROM {config.metric_view_dimensions}"))

# COMMAND ----------

print("Joins:")
display(spark.sql(f"SELECT * FROM {config.metric_view_joins}"))

# COMMAND ----------

print("Dependencies (Lineage):")
display(spark.sql(f"SELECT * FROM {config.metric_dependencies}"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Sample Queries for UI

# COMMAND ----------

# Query 1: List all metrics with their view and aggregation type
print("All metrics with aggregation types:")
display(spark.sql(f"""
SELECT 
    m.metric_id,
    m.metric_name,
    m.metric_expr,
    m.aggregation_type,
    v.source_table,
    v.lifecycle_status
FROM {config.metrics_table} m
JOIN {config.metric_view_registry} v ON m.metric_view_id = v.metric_view_id
ORDER BY m.metric_view_id, m.metric_name
"""))

# COMMAND ----------

# Query 2: Metric detail with dependencies
print("Metric detail with 'where it came from':")
display(spark.sql(f"""
SELECT 
    m.metric_id,
    m.metric_name,
    m.metric_expr,
    d.dependency_type,
    d.dependency_value,
    d.resolved_from
FROM {config.metrics_table} m
LEFT JOIN {config.metric_dependencies} d ON m.metric_id = d.metric_id
ORDER BY m.metric_id, d.dependency_type
"""))

# COMMAND ----------

# Query 3: View with all its components
print("View with joins and dimensions:")
display(spark.sql(f"""
SELECT 
    v.metric_view_id,
    v.source_table,
    j.join_name,
    j.join_source,
    j.join_condition,
    dim.dimension_name,
    dim.dimension_expr,
    dim.referenced_join
FROM {config.metric_view_registry} v
LEFT JOIN {config.metric_view_joins} j ON v.metric_view_id = j.metric_view_id
LEFT JOIN {config.metric_view_dimensions} dim ON v.metric_view_id = dim.metric_view_id
ORDER BY v.metric_view_id
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Reconciliation: Match Proposals to Harvested Metrics

# COMMAND ----------

def run_reconciliation():
    """
    Match pending bindings to harvested metrics.
    Updates binding status and proposal status when matches are found.
    """
    from datetime import datetime
    import uuid
    
    bindings_table = f"{config.registry_catalog}.{config.registry_schema}.metric_bindings"
    proposals_table = f"{config.registry_catalog}.{config.registry_schema}.metric_proposals"
    events_table = f"{config.registry_catalog}.{config.registry_schema}.metric_reconciliation_events"
    metrics_table = config.metrics_table
    
    now = datetime.utcnow()
    
    # Check if tables exist
    try:
        spark.sql(f"SELECT 1 FROM {bindings_table} LIMIT 1")
    except Exception as e:
        print(f"Bindings table not found, skipping reconciliation: {e}")
        return {"skipped": True, "reason": "bindings table not found"}
    
    # Get pending bindings
    try:
        pending_df = spark.sql(f"""
            SELECT b.*, p.proposal_status
            FROM {bindings_table} b
            JOIN {proposals_table} p ON b.proposal_id = p.proposal_id
            WHERE b.binding_status IN ('UNBOUND', 'BOUND_PENDING_HARVEST')
        """)
        pending = pending_df.collect()
    except Exception as e:
        print(f"Error getting pending bindings: {e}")
        return {"error": str(e)}
    
    confirmed = 0
    missing = 0
    
    for row in pending:
        binding_id = row.binding_id
        proposal_id = row.proposal_id
        metric_view_id = row.metric_view_id
        uc_measure_name = row.uc_measure_name
        proposal_status = row.proposal_status
        
        # Check if measure exists in harvested data
        check_df = spark.sql(f"""
            SELECT metric_id FROM {metrics_table}
            WHERE metric_view_id = '{metric_view_id}'
            AND metric_name = '{uc_measure_name}'
        """)
        exists = check_df.count() > 0
        
        if exists:
            # Update binding to confirmed
            spark.sql(f"""
                UPDATE {bindings_table}
                SET binding_status = 'BOUND_CONFIRMED',
                    updated_at = TIMESTAMP '{now.isoformat()}'
                WHERE binding_id = '{binding_id}'
            """)
            
            # Update proposal to IMPLEMENTED if it was ACCEPTED
            if proposal_status == 'ACCEPTED':
                spark.sql(f"""
                    UPDATE {proposals_table}
                    SET proposal_status = 'IMPLEMENTED',
                        updated_at = TIMESTAMP '{now.isoformat()}'
                    WHERE proposal_id = '{proposal_id}'
                """)
            
            # Log event
            event_id = str(uuid.uuid4())
            spark.sql(f"""
                INSERT INTO {events_table}
                VALUES ('{event_id}', '{proposal_id}', '{metric_view_id}', '{uc_measure_name}',
                        'HARVEST_CONFIRMED', NULL, TIMESTAMP '{now.isoformat()}', NULL)
            """)
            
            confirmed += 1
            print(f"✓ Confirmed binding: {proposal_id} -> {metric_view_id}::{uc_measure_name}")
        else:
            # Log pending event
            event_id = str(uuid.uuid4())
            spark.sql(f"""
                INSERT INTO {events_table}
                VALUES ('{event_id}', '{proposal_id}', '{metric_view_id}', '{uc_measure_name}',
                        'HARVEST_MISSING', NULL, TIMESTAMP '{now.isoformat()}', NULL)
            """)
            missing += 1
            print(f"⏳ Still pending: {proposal_id} -> {metric_view_id}::{uc_measure_name}")
    
    return {
        "bindings_checked": len(pending),
        "confirmed": confirmed,
        "still_pending": missing
    }

# Run reconciliation after harvest
try:
    reconciliation_result = run_reconciliation()
    print(f"\n✓ Reconciliation complete: {reconciliation_result}")
except Exception as e:
    print(f"Reconciliation skipped or failed: {e}")
    reconciliation_result = {"skipped": True}

# COMMAND ----------

# MAGIC %md
# MAGIC ## Return Stats

# COMMAND ----------

try:
    result = {
        "run_id": harvest_stats.run_id,
        "metric_views_found": harvest_stats.metric_views_found,
        "metrics_extracted": harvest_stats.metrics_extracted,
        "dimensions_extracted": harvest_stats.dimensions_extracted,
        "joins_extracted": harvest_stats.joins_extracted,
        "dependencies_extracted": harvest_stats.dependencies_extracted,
        "reconciliation": reconciliation_result if 'reconciliation_result' in dir() else None,
        "status": "SUCCESS" if harvest_stats.errors == 0 else "COMPLETED_WITH_ERRORS"
    }
    dbutils.notebook.exit(json.dumps(result))
except Exception as e:
    print(f"Exit error: {e}")
    dbutils.notebook.exit(json.dumps({"status": "ERROR", "error": str(e)}))
