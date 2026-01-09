# SLOM Registry - Semantic Layer Operating Model

A production-grade Databricks App for managing and governing semantic layer metrics. SLOM Registry provides a unified platform for creating, versioning, certifying, and tracking the usage of business metrics across your organization.

![SLOM Registry](https://img.shields.io/badge/SLOM-Registry-blue?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.11+-green?style=flat-square)
![React](https://img.shields.io/badge/React-18-blue?style=flat-square)
![TypeScript](https://img.shields.io/badge/TypeScript-5.3-blue?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109-teal?style=flat-square)

## Features

### Core Functionality
- 📊 **Metrics Catalog** - Browse, search, and filter metrics across business domains
- 📝 **Version Control** - Track changes to metric definitions and logic over time
- ✅ **Certification Workflow** - Request and approve metric certifications with RBAC
- 📈 **Usage Analytics** - Monitor how metrics are being consumed
- 🔗 **Impact Analysis** - Understand downstream dependencies (dashboards, pipelines)
- 📋 **Activity Feed** - Real-time audit trail of all registry changes

### Security & Governance
- 🔐 **JWT Authentication** - Secure token-based auth with httpOnly cookies
- 🛡️ **Role-Based Access Control (RBAC)** - Four roles with granular permissions:
  - **Viewer**: Read-only access to metrics
  - **Analyst**: Create drafts and propose changes
  - **Steward**: Approve requests and certify metrics
  - **Admin**: Full system access including user management

### Developer Experience
- 🎨 **Modern UI** - Clean enterprise aesthetic with Tailwind CSS and shadcn/ui
- 🚀 **Demo Mode** - Built-in demo data and scenario simulation
- 📱 **Responsive Design** - Works on desktop and tablet
- 🌙 **Dark Mode** - Toggle between light and dark themes

## Architecture

```
slom-demo/
├── backend/                 # Python FastAPI backend
│   ├── app/
│   │   ├── auth/           # JWT & RBAC implementation
│   │   ├── db/             # Lakebase integration & migrations
│   │   ├── models/         # Pydantic data models
│   │   ├── routes/         # API endpoints
│   │   ├── config.py       # Settings management
│   │   └── main.py         # FastAPI application
│   ├── requirements.txt
│   └── run.py
│
├── frontend/               # React + TypeScript frontend
│   ├── src/
│   │   ├── components/     # UI components (shadcn/ui)
│   │   ├── lib/            # Utilities, API client, auth context
│   │   ├── pages/          # Route pages
│   │   └── types/          # TypeScript definitions
│   ├── package.json
│   └── vite.config.ts
│
└── README.md
```

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- npm or yarn

### 1. Clone and Setup

```bash
# Navigate to project
cd slom-demo

# Backend setup
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Frontend setup
cd ../frontend
npm install
```

### 2. Configure Environment

Create a `.env` file in the `backend/` directory:

```env
# Application
APP_ENV=development
DEBUG=true
DEMO_MODE=true

# JWT (change in production!)
JWT_SECRET_KEY=your-super-secret-key-change-this

# Databricks Lakebase (optional in demo mode)
DATABRICKS_HOST=your-workspace.cloud.databricks.com
DATABRICKS_TOKEN=your-token
DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/your-warehouse
DATABRICKS_CATALOG=slom_registry
DATABRICKS_SCHEMA=main
```

### 3. Run the Application

**Terminal 1 - Backend:**
```bash
cd backend
source venv/bin/activate
python run.py
```

**Terminal 2 - Frontend:**
```bash
cd frontend
npm run dev
```

### 4. Access the App

Open [http://localhost:5173](http://localhost:5173) in your browser.

#### Demo Credentials

| Role | Email | Password |
|------|-------|----------|
| Admin | admin@example.com | admin123 |
| Steward | sarah.steward@example.com | steward123 |
| Analyst | ana.analyst@example.com | analyst123 |
| Viewer | viewer@example.com | viewer123 |

Or use the **Quick Login** buttons on the login page.

## Demo Mode

Demo mode runs without a Databricks connection using in-memory storage. It includes:

- **6 pre-configured users** across all roles
- **25+ sample metrics** across Finance, Supply Chain, Operations, Sales, and Marketing domains
- **Sample approval requests** and activity logs
- **Usage and impact data** for demonstration

### Run Demo Scenario

Click the **"Run Demo Scenario"** button on the Overview page to simulate a complete metric lifecycle:

1. Draft metric creation
2. Implementation logic added
3. Certification requested
4. Steward review
5. Approval and certification
6. Dashboard/pipeline adoption
7. Evolution to v2

## API Reference

### Authentication
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/login` | POST | Authenticate with email/password |
| `/api/demo-login` | POST | Demo mode login with role selection |
| `/api/logout` | POST | Clear authentication |
| `/api/me` | GET | Get current user info |

### Metrics
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/metrics` | GET | List metrics with filters |
| `/api/metrics` | POST | Create new metric |
| `/api/metrics/{id}` | GET | Get metric details |
| `/api/metrics/{id}` | PUT | Update metric |
| `/api/metrics/{id}/versions` | GET | List metric versions |
| `/api/metrics/{id}/versions` | POST | Create new version |
| `/api/metrics/{id}/usage` | GET | Get usage statistics |
| `/api/metrics/{id}/impact` | GET | Get impact analysis |

### Approvals
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/approvals` | GET | List approval requests |
| `/api/approvals` | POST | Create approval request |
| `/api/approvals/{id}/approve` | POST | Approve request |
| `/api/approvals/{id}/request-changes` | POST | Request changes |
| `/api/approvals/{id}/reject` | POST | Reject request |

### Admin
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/admin/users` | GET | List all users |
| `/api/admin/users` | POST | Create user |
| `/api/admin/users/{id}` | PUT | Update user |
| `/api/admin/users/{id}` | DELETE | Deactivate user |
| `/api/admin/domains` | GET | List domains |
| `/api/admin/stats` | GET | Get admin statistics |

### Activity
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/activity` | GET | List activity logs |

## Databricks Lakebase Configuration

### Production Setup

1. **Create a SQL Warehouse** in your Databricks workspace

2. **Set environment variables:**
   ```env
   DEMO_MODE=false
   DATABRICKS_HOST=your-workspace.cloud.databricks.com
   DATABRICKS_TOKEN=your-personal-access-token
   DATABRICKS_HTTP_PATH=/sql/1.0/warehouses/your-warehouse-id
   DATABRICKS_CATALOG=slom_registry
   DATABRICKS_SCHEMA=main
   ```

3. **Run migrations** - Tables are created automatically on startup:
   - `users` - User accounts
   - `metrics` - Metric definitions
   - `metric_versions` - Version history
   - `approvals` - Approval requests
   - `approval_comments` - Review comments
   - `activity_logs` - Audit trail
   - `usage_daily` - Query statistics
   - `impact` - Dependency tracking

### Seed Data

To populate demo data in production mode:

```python
from app.db.seed import seed_demo_data
seed_demo_data()
```

## RBAC Permissions Matrix

| Permission | Viewer | Analyst | Steward | Admin |
|------------|:------:|:-------:|:-------:|:-----:|
| Read Metrics | ✓ | ✓ | ✓ | ✓ |
| Create Metrics | | ✓ | ✓ | ✓ |
| Update Metrics | | ✓ | ✓ | ✓ |
| Create Versions | | ✓ | ✓ | ✓ |
| Request Approval | | ✓ | ✓ | ✓ |
| Approve Requests | | | ✓ | ✓ |
| Certify Metrics | | | ✓ | ✓ |
| Deprecate Metrics | | | ✓ | ✓ |
| Delete Metrics | | | | ✓ |
| Manage Users | | | | ✓ |
| Admin Panel | | | | ✓ |

## Deployment

### Databricks Apps

#### Option 1: Deploy via Databricks UI

1. **Build the frontend** (requires Node.js):
   ```bash
   cd frontend
   npm install
   npm run build
   ```

2. **Zip the project**:
   ```bash
   cd ..
   zip -r slom-registry.zip backend frontend/dist app.yaml README.md -x "backend/venv/*" -x "*__pycache__*"
   ```

3. **Deploy in Databricks**:
   - Go to your Databricks workspace
   - Navigate to **Compute** → **Apps**
   - Click **Create App**
   - Upload the zip file or connect to your Git repository
   - Configure environment variables
   - Click **Deploy**

#### Option 2: Deploy via Databricks CLI

1. **Install Databricks CLI**:
   ```bash
   pip install databricks-cli
   databricks configure --token
   ```

2. **Build and deploy**:
   ```bash
   # Build frontend
   cd frontend && npm install && npm run build && cd ..
   
   # Deploy using bundle
   databricks bundle deploy --target prod
   ```

#### Option 3: Git Integration

1. Push this repository to GitHub/GitLab
2. In Databricks, create a new App from Git repository
3. Point to your repository and configure the entrypoint

### Docker (Alternative)

```dockerfile
# Example Dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY backend/ ./backend/
COPY frontend/dist/ ./frontend/dist/

RUN pip install -r backend/requirements.txt

EXPOSE 8000
CMD ["python", "backend/run.py"]
```

## Development

### Backend Development

```bash
cd backend
source venv/bin/activate
python run.py  # Runs with hot reload
```

### Frontend Development

```bash
cd frontend
npm run dev     # Dev server with HMR
npm run build   # Production build
npm run lint    # Run ESLint
```

### Code Style

- **Python**: Follow PEP 8, use type hints
- **TypeScript**: Strict mode enabled, prefer explicit types
- **Components**: Functional components with hooks

## Tech Stack

### Backend
- **FastAPI** - Modern async Python framework
- **Pydantic** - Data validation and settings management
- **python-jose** - JWT token handling
- **passlib** - Password hashing (bcrypt)
- **databricks-sql-connector** - Lakebase connectivity

### Frontend
- **React 18** - UI framework
- **TypeScript** - Type safety
- **Vite** - Build tool
- **Tailwind CSS** - Utility-first styling
- **shadcn/ui** - Component library (Radix UI primitives)
- **Recharts** - Data visualization
- **React Router** - Client-side routing
- **Lucide React** - Icons

## License

MIT License - See LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

---

Built with ❤️ for the data community
