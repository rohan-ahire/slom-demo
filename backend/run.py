#!/usr/bin/env python3
"""Run the SLOM Registry backend server."""
import os
import uvicorn

if __name__ == "__main__":
    # Get port from environment (Databricks Apps uses PORT env var)
    port = int(os.environ.get("PORT", 8000))
    
    # In production, disable reload
    is_dev = os.environ.get("APP_ENV", "development") == "development"
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=is_dev,
        log_level="info"
    )
