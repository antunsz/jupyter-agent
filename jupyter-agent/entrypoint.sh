#!/bin/bash

# Jupyter Agent 2 - Docker Entrypoint Script
# Ensures correct permissions for mounted volumes

echo "🚀 Starting Jupyter Agent 2..."

# Ensure directories exist and have correct permissions
echo "📁 Setting up directories..."
mkdir -p /tmp/jupyter-agent /app/user_data/workspaces
chmod -R 755 /tmp/jupyter-agent /app/user_data || true
find /tmp/jupyter-agent -type f -exec chmod 644 {} \; 2>/dev/null || true
find /app/user_data -type f -exec chmod 644 {} \; 2>/dev/null || true

# Remove any problematic notebook file
rm -f /tmp/jupyter-agent/jupyter-agent.ipynb 2>/dev/null || true

echo "✅ Directories configured"
echo "🐍 Starting Python application..."

# Execute the main command
exec "$@"
