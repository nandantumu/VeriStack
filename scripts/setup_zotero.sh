#!/bin/bash
# Setup script for Zotero integration

echo "VeriStack - Zotero Integration Setup"
echo "====================================="
echo ""

# Create secrets directory
mkdir -p secrets

# Prompt for Zotero API Key
echo "Step 1: Zotero API Key"
echo "----------------------"
echo "Get your API key from: https://www.zotero.org/settings/keys"
echo ""
read -p "Enter your Zotero API Key: " ZOTERO_API_KEY

if [ -z "$ZOTERO_API_KEY" ]; then
    echo "Error: API Key cannot be empty"
    exit 1
fi

echo "$ZOTERO_API_KEY" > secrets/zotero_api_key.secret
echo "✓ API Key saved to secrets/zotero_api_key.secret"
echo ""

# Prompt for Zotero Library ID
echo "Step 2: Zotero Library ID"
echo "-------------------------"
echo "For personal library: Find your User ID at https://www.zotero.org/settings/keys"
echo "For group library: Use the group ID from the group's URL"
echo ""
read -p "Enter your Zotero Library ID: " ZOTERO_LIBRARY_ID

if [ -z "$ZOTERO_LIBRARY_ID" ]; then
    echo "Error: Library ID cannot be empty"
    exit 1
fi

echo "$ZOTERO_LIBRARY_ID" > secrets/zotero_library_id.secret
echo "✓ Library ID saved to secrets/zotero_library_id.secret"
echo ""

# Prompt for Library Type
echo "Step 3: Library Type"
echo "--------------------"
read -p "Is this a group library? (y/N): " IS_GROUP

if [[ "$IS_GROUP" =~ ^[Yy]$ ]]; then
    LIBRARY_TYPE="group"
else
    LIBRARY_TYPE="user"
fi

# Update .env.example or create .env
if [ -f ".env" ]; then
    # Update existing .env
    if grep -q "^ZOTERO_LIBRARY_TYPE=" .env; then
        sed -i "s/^ZOTERO_LIBRARY_TYPE=.*/ZOTERO_LIBRARY_TYPE=$LIBRARY_TYPE/" .env
    else
        echo "ZOTERO_LIBRARY_TYPE=$LIBRARY_TYPE" >> .env
    fi
    echo "✓ Updated .env with ZOTERO_LIBRARY_TYPE=$LIBRARY_TYPE"
else
    # Create .env from .env.example
    cp .env.example .env
    sed -i "s/^ZOTERO_LIBRARY_TYPE=.*/ZOTERO_LIBRARY_TYPE=$LIBRARY_TYPE/" .env
    echo "✓ Created .env with ZOTERO_LIBRARY_TYPE=$LIBRARY_TYPE"
fi

echo ""
echo "Setup Complete!"
echo "==============="
echo ""
echo "Next steps:"
echo "1. Rebuild and restart services:"
echo "   docker compose down"
echo "   docker compose up --build -d"
echo ""
echo "2. Navigate to the Documents page and click 'Show Zotero Library'"
echo ""
