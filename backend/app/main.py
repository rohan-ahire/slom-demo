"""FastAPI application for SLOM Registry."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
import os

from .config import settings
from .routes import api_router
from .db import run_migrations, seed_demo_data


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    print(f"Starting {settings.app_name}...")
    print(f"Environment: {settings.app_env}")
    print(f"Demo mode: {settings.demo_mode}")
    
    # Run migrations
    run_migrations()
    
    # Seed demo data if in demo mode
    if settings.demo_mode:
        seed_demo_data()
    
    yield
    
    # Shutdown
    print("Shutting down...")


app = FastAPI(
    title=settings.app_name,
    description="Semantic Layer Operating Model Registry - Manage and govern your metrics",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],  # Allow all for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(api_router, prefix="/api")


# Health check
@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "app": settings.app_name,
        "demo_mode": settings.demo_mode
    }


# Serve static frontend files in production
frontend_dist = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")
if os.path.exists(frontend_dist):
    app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dist, "assets")), name="assets")
    
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """Serve SPA for all non-API routes."""
        index_path = os.path.join(frontend_dist, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        return {"error": "Frontend not built"}
# Check for static HTML frontend
static_dir = os.path.join(os.path.dirname(__file__), "..", "..", "static")
if os.path.exists(os.path.join(static_dir, "index.html")):
    @app.get("/", response_class=HTMLResponse)
    async def serve_static_index():
        """Serve static HTML frontend."""
        with open(os.path.join(static_dir, "index.html"), "r") as f:
            return f.read()
elif not os.path.exists(frontend_dist):
    # Fallback landing page when no frontend exists
    @app.get("/", response_class=HTMLResponse)
    async def landing_page():
        """Landing page when frontend isn't built."""
        return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SLOM Registry - API</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            background: linear-gradient(135deg, #1e3a5f 0%, #0d1b2a 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #e0e7ef;
        }
        .container {
            text-align: center;
            padding: 3rem;
            background: rgba(255,255,255,0.05);
            border-radius: 24px;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255,255,255,0.1);
            max-width: 600px;
        }
        .logo {
            width: 80px;
            height: 80px;
            background: #3b82f6;
            border-radius: 20px;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 1.5rem;
            font-size: 2rem;
        }
        h1 { font-size: 2.5rem; margin-bottom: 0.5rem; }
        .subtitle { color: #94a3b8; margin-bottom: 2rem; }
        .status {
            background: rgba(16, 185, 129, 0.2);
            border: 1px solid rgba(16, 185, 129, 0.5);
            padding: 0.75rem 1.5rem;
            border-radius: 12px;
            display: inline-block;
            margin-bottom: 2rem;
        }
        .status::before { content: "●"; color: #10b981; margin-right: 8px; }
        .links { display: flex; gap: 1rem; justify-content: center; flex-wrap: wrap; }
        a {
            background: #3b82f6;
            color: white;
            padding: 0.75rem 1.5rem;
            border-radius: 12px;
            text-decoration: none;
            transition: all 0.2s;
        }
        a:hover { background: #2563eb; transform: translateY(-2px); }
        a.outline {
            background: transparent;
            border: 1px solid rgba(255,255,255,0.3);
        }
        a.outline:hover { background: rgba(255,255,255,0.1); }
        .info { margin-top: 2rem; font-size: 0.875rem; color: #64748b; }
        code {
            background: rgba(0,0,0,0.3);
            padding: 0.25rem 0.5rem;
            border-radius: 6px;
            font-family: 'JetBrains Mono', monospace;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="logo">📊</div>
        <h1>SLOM Registry</h1>
        <p class="subtitle">Semantic Layer Operating Model</p>
        <div class="status">API Server Running</div>
        <div class="links">
            <a href="/docs">API Documentation</a>
            <a href="/api/health" class="outline">Health Check</a>
            <a href="/redoc" class="outline">ReDoc</a>
        </div>
        <div class="info">
            <p>Frontend is not built. Run <code>npm install && npm run dev</code> in the frontend folder.</p>
            <p style="margin-top: 0.5rem;">Or access the API directly at <code>/api/*</code></p>
        </div>
    </div>
</body>
</html>
        """
