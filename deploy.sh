#!/bin/bash
# SLOM Registry - Databricks App Deployment Script
# Run this script in your terminal (not Cursor's terminal)

set -e

WORKSPACE_HOST="https://e2-demo-field-eng.cloud.databricks.com"
PROFILE_NAME="e2-demo"

echo "🚀 SLOM Registry Deployment to Databricks Apps"
echo "================================================"
echo ""

# Check if databricks CLI is installed
if ! command -v databricks &> /dev/null; then
    echo "❌ Databricks CLI not found. Install with: pip install databricks-cli"
    exit 1
fi

# Authenticate if needed
echo "🔐 Checking authentication..."
if ! databricks auth describe --host "$WORKSPACE_HOST" &> /dev/null; then
    echo "📱 Opening browser for authentication..."
    databricks auth login --host "$WORKSPACE_HOST" -p "$PROFILE_NAME"
fi

# Verify authentication
echo "✅ Authenticated to: $WORKSPACE_HOST"
echo ""

# Deploy using bundle
echo "📦 Deploying SLOM Registry app..."
cd "$(dirname "$0")"

# Validate the bundle
echo "🔍 Validating bundle..."
databricks bundle validate -p "$PROFILE_NAME" || {
    echo ""
    echo "⚠️  Bundle validation had issues. Trying direct app deployment..."
    
    # Alternative: Deploy using apps create/deploy commands
    echo "🔄 Creating app via API..."
    
    # Check if app exists
    APP_EXISTS=$(databricks apps list -p "$PROFILE_NAME" 2>/dev/null | grep -c "slom-registry" || true)
    
    if [ "$APP_EXISTS" -eq 0 ]; then
        echo "📝 Creating new app: slom-registry"
        databricks apps create slom-registry \
            --description "SLOM Registry - Semantic Layer Operating Model" \
            -p "$PROFILE_NAME" || true
    fi
    
    echo "📤 Deploying code..."
    databricks apps deploy slom-registry . -p "$PROFILE_NAME"
    
    echo ""
    echo "✅ Deployment complete!"
    echo "🌐 Access your app at: $WORKSPACE_HOST/apps/slom-registry"
    exit 0
}

# Deploy using bundle
echo "🚀 Deploying bundle..."
databricks bundle deploy -p "$PROFILE_NAME"

echo ""
echo "✅ Deployment complete!"
echo "🌐 Access your app in Databricks workspace under Compute → Apps"
