"""Seed data for demo mode."""
import uuid
from datetime import datetime, timedelta, timezone, date
import random

from ..auth.jwt import get_password_hash
from ..models.user import UserRole
from ..models.metric import MetricStatus
from ..models.approval import ApprovalStatus
from ..models.activity import ActivityAction
from .lakebase import get_db


def generate_id() -> str:
    """Generate a unique ID."""
    return str(uuid.uuid4())


def seed_demo_data():
    """Seed demo data into the database."""
    db = get_db()
    
    now = datetime.now(timezone.utc)
    
    # Seed users
    users = [
        {
            "id": "user-admin",
            "email": "admin@example.com",
            "name": "Alex Admin",
            "password_hash": get_password_hash("admin123"),
            "role": UserRole.ADMIN.value,
            "domain": None,
            "is_active": True,
            "created_at": now - timedelta(days=90),
            "updated_at": now - timedelta(days=90)
        },
        {
            "id": "user-steward-1",
            "email": "sarah.steward@example.com",
            "name": "Sarah Steward",
            "password_hash": get_password_hash("steward123"),
            "role": UserRole.STEWARD.value,
            "domain": "Finance",
            "is_active": True,
            "created_at": now - timedelta(days=85),
            "updated_at": now - timedelta(days=85)
        },
        {
            "id": "user-steward-2",
            "email": "marcus.metrics@example.com",
            "name": "Marcus Metrics",
            "password_hash": get_password_hash("steward123"),
            "role": UserRole.STEWARD.value,
            "domain": "Supply Chain",
            "is_active": True,
            "created_at": now - timedelta(days=80),
            "updated_at": now - timedelta(days=80)
        },
        {
            "id": "user-analyst-1",
            "email": "ana.analyst@example.com",
            "name": "Ana Analyst",
            "password_hash": get_password_hash("analyst123"),
            "role": UserRole.ANALYST.value,
            "domain": "Finance",
            "is_active": True,
            "created_at": now - timedelta(days=75),
            "updated_at": now - timedelta(days=75)
        },
        {
            "id": "user-analyst-2",
            "email": "bob.builder@example.com",
            "name": "Bob Builder",
            "password_hash": get_password_hash("analyst123"),
            "role": UserRole.ANALYST.value,
            "domain": "Operations",
            "is_active": True,
            "created_at": now - timedelta(days=70),
            "updated_at": now - timedelta(days=70)
        },
        {
            "id": "user-viewer",
            "email": "viewer@example.com",
            "name": "Victor Viewer",
            "password_hash": get_password_hash("viewer123"),
            "role": UserRole.VIEWER.value,
            "domain": None,
            "is_active": True,
            "created_at": now - timedelta(days=60),
            "updated_at": now - timedelta(days=60)
        }
    ]
    
    for user in users:
        db.demo_insert("users", user)
    
    # Seed metrics across domains
    domains = ["Finance", "Supply Chain", "Operations", "Sales", "Marketing"]
    
    finance_metrics = [
        ("Revenue", "Total revenue across all channels", "SUM(order_total) WHERE order_status = 'completed'"),
        ("Gross Margin", "Revenue minus cost of goods sold", "(revenue - cogs) / revenue * 100"),
        ("EBITDA", "Earnings before interest, taxes, depreciation, and amortization", "operating_income + depreciation + amortization"),
        ("Net Income", "Total profit after all expenses", "revenue - total_expenses"),
        ("Operating Expenses", "Total operational costs", "SUM(expense_amount) WHERE expense_type = 'operating'"),
        ("Cash Flow", "Net cash movement", "cash_inflow - cash_outflow"),
        ("Days Sales Outstanding", "Average collection period", "accounts_receivable / (revenue / 365)"),
        ("Accounts Payable Turnover", "Payment efficiency", "cogs / average_accounts_payable"),
    ]
    
    supply_chain_metrics = [
        ("Inventory Turnover", "How often inventory is sold and replaced", "cogs / average_inventory"),
        ("Order Fill Rate", "Percentage of orders fulfilled completely", "complete_orders / total_orders * 100"),
        ("On-Time Delivery", "Orders delivered by promised date", "on_time_deliveries / total_deliveries * 100"),
        ("Supplier Lead Time", "Average time from order to delivery", "AVG(delivery_date - order_date)"),
        ("Carrying Cost", "Cost of holding inventory", "inventory_value * carrying_rate"),
        ("Stockout Rate", "Frequency of inventory shortages", "stockout_events / total_demand_events * 100"),
    ]
    
    operations_metrics = [
        ("Production Efficiency", "Output vs theoretical capacity", "actual_output / max_capacity * 100"),
        ("Defect Rate", "Percentage of defective products", "defective_units / total_units * 100"),
        ("Equipment Utilization", "Usage of production equipment", "operating_hours / available_hours * 100"),
        ("Cycle Time", "Time to complete one unit", "AVG(end_time - start_time)"),
        ("First Pass Yield", "Units passing QC on first attempt", "first_pass_units / total_units * 100"),
    ]
    
    sales_metrics = [
        ("Customer Acquisition Cost", "Cost to acquire a new customer", "sales_marketing_cost / new_customers"),
        ("Customer Lifetime Value", "Total value of a customer relationship", "avg_order_value * purchase_frequency * customer_lifespan"),
        ("Conversion Rate", "Visitors who become customers", "conversions / total_visitors * 100"),
        ("Average Order Value", "Mean transaction amount", "SUM(order_total) / COUNT(orders)"),
        ("Sales Pipeline Value", "Total potential revenue", "SUM(opportunity_value) WHERE stage != 'closed'"),
    ]
    
    marketing_metrics = [
        ("Return on Ad Spend", "Revenue per advertising dollar", "revenue_attributed / ad_spend"),
        ("Cost Per Lead", "Marketing cost per qualified lead", "marketing_spend / qualified_leads"),
        ("Email Open Rate", "Percentage of opened emails", "opened_emails / delivered_emails * 100"),
        ("Website Traffic", "Total site visitors", "COUNT(DISTINCT session_id)"),
    ]
    
    all_metrics = [
        (finance_metrics, "Finance", "user-steward-1"),
        (supply_chain_metrics, "Supply Chain", "user-steward-2"),
        (operations_metrics, "Operations", "user-analyst-2"),
        (sales_metrics, "Sales", "user-analyst-1"),
        (marketing_metrics, "Marketing", "user-analyst-1"),
    ]
    
    metric_id_map = {}
    
    for metric_list, domain, owner in all_metrics:
        for i, (name, definition, logic) in enumerate(metric_list):
            metric_id = generate_id()
            days_ago = random.randint(10, 80)
            
            # Vary status based on age
            if days_ago > 60:
                status = MetricStatus.CERTIFIED.value
            elif days_ago > 30:
                status = random.choice([MetricStatus.CERTIFIED.value, MetricStatus.DRAFT.value])
            else:
                status = MetricStatus.DRAFT.value
            
            # Some older metrics are deprecated
            if days_ago > 70 and random.random() < 0.1:
                status = MetricStatus.DEPRECATED.value
            
            metric = {
                "id": metric_id,
                "name": name,
                "domain": domain,
                "status": status,
                "description": f"Measures {name.lower()} for {domain.lower()} analytics.",
                "definition_text": definition,
                "logic_text": f"-- {name} Calculation\nSELECT\n  {logic}\nFROM analytics.{domain.lower().replace(' ', '_')}_facts",
                "owner": owner,
                "steward": "user-steward-1" if domain == "Finance" else "user-steward-2",
                "version": random.randint(1, 3),
                "created_at": now - timedelta(days=days_ago),
                "updated_at": now - timedelta(days=random.randint(1, days_ago))
            }
            
            db.demo_insert("metrics", metric)
            metric_id_map[name] = metric_id
            
            # Create initial version
            version = {
                "id": generate_id(),
                "metric_id": metric_id,
                "version": 1,
                "created_at": metric["created_at"],
                "created_by": owner,
                "change_summary": "Initial version",
                "logic_text": metric["logic_text"],
                "definition_text": metric["definition_text"]
            }
            db.demo_insert("metric_versions", version)
    
    # Seed some pending approval requests
    pending_metrics = db.demo_query("metrics", {"status": MetricStatus.DRAFT.value}, limit=3)
    for metric in pending_metrics[:2]:
        approval = {
            "id": generate_id(),
            "metric_id": metric["id"],
            "from_version": metric["version"],
            "to_version": metric["version"] + 1,
            "status": ApprovalStatus.PENDING.value,
            "requested_by": metric["owner"],
            "requested_at": now - timedelta(days=random.randint(1, 5))
        }
        db.demo_insert("approvals", approval)
    
    # Seed activity logs
    activities = [
        (ActivityAction.METRIC_CREATED, "metric", "Revenue", "Created metric: Revenue"),
        (ActivityAction.METRIC_CERTIFIED, "metric", "Gross Margin", "Certified metric: Gross Margin"),
        (ActivityAction.VERSION_CREATED, "version", "EBITDA", "Created version 2 of EBITDA"),
        (ActivityAction.APPROVAL_REQUESTED, "approval", "Net Income", "Requested certification for Net Income"),
        (ActivityAction.METRIC_UPDATED, "metric", "Customer Acquisition Cost", "Updated CAC calculation logic"),
    ]
    
    for i, (action, entity_type, entity_name, summary) in enumerate(activities):
        activity = {
            "id": generate_id(),
            "ts": now - timedelta(hours=i * 4 + random.randint(0, 3)),
            "actor_id": random.choice(["user-analyst-1", "user-steward-1", "user-steward-2"]),
            "actor_name": random.choice(["Ana Analyst", "Sarah Steward", "Marcus Metrics"]),
            "action": action.value,
            "entity_type": entity_type,
            "entity_id": metric_id_map.get(entity_name, generate_id()),
            "entity_name": entity_name,
            "summary": summary,
            "metadata": None
        }
        db.demo_insert("activity_logs", activity)
    
    # Seed usage data
    for metric_id in list(metric_id_map.values())[:10]:
        for days_ago in range(30):
            usage = {
                "id": f"{metric_id}-{days_ago}",
                "metric_id": metric_id,
                "date": (now - timedelta(days=days_ago)).date().isoformat(),
                "count": random.randint(5, 200),
                "unique_users": random.randint(2, 50)
            }
            db.demo_insert("usage_daily", usage)
    
    # Seed impact data
    dashboard_names = ["Executive KPIs", "Finance Overview", "Operations Dashboard", "Sales Tracker", "Marketing Analytics"]
    pipeline_names = ["Daily ETL", "Hourly Refresh", "Real-time Sync", "Weekly Aggregation"]
    
    for metric_id in list(metric_id_map.values())[:15]:
        num_dashboards = random.randint(1, 4)
        num_pipelines = random.randint(0, 2)
        
        impact = {
            "id": metric_id,
            "metric_id": metric_id,
            "dashboards": [
                {"id": generate_id(), "name": name, "url": f"/dashboards/{generate_id()[:8]}"}
                for name in random.sample(dashboard_names, num_dashboards)
            ],
            "pipelines": [
                {"id": generate_id(), "name": name, "job_id": generate_id()[:8]}
                for name in random.sample(pipeline_names, num_pipelines)
            ],
            "queries_count": random.randint(10, 500),
            "downstream_metrics": [],
            "last_analyzed": (now - timedelta(hours=random.randint(1, 48))).isoformat()
        }
        db.demo_insert("impact", impact)
    
    print(f"Seeded demo data: {len(users)} users, {len(metric_id_map)} metrics")
