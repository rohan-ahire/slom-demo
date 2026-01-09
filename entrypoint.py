#!/usr/bin/env python3
"""Databricks App entrypoint for SLOM Registry."""
import subprocess
import sys
import os

# Change to backend directory
os.chdir(os.path.join(os.path.dirname(__file__), "backend"))

# Add backend to path
sys.path.insert(0, os.getcwd())

# Install requirements if needed
print("Installing requirements...")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"], check=True)

# Now run the app
print("Starting SLOM Registry...")
import uvicorn

port = int(os.environ.get("PORT", 8000))
uvicorn.run("app.main:app", host="0.0.0.0", port=port, log_level="info")
