#!/bin/bash
# Restore script for VeriStack volumes

set -e

# Configuration
BACKUP_PATH="${1}"

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}VeriStack Restore Script${NC}"
echo "================================"
echo ""

# Check if backup path is provided
if [ -z "${BACKUP_PATH}" ]; then
    echo -e "${RED}Error: Backup path not provided${NC}"
    echo "Usage: $0 <backup_path>"
    exit 1
fi

# Check if backup path exists
if [ ! -d "${BACKUP_PATH}" ]; then
    echo -e "${RED}Error: Backup directory does not exist: ${BACKUP_PATH}${NC}"
    exit 1
fi

echo -e "${YELLOW}Stopping containers...${NC}"
docker compose down

echo ""
echo -e "${YELLOW}Restoring volumes...${NC}"

# Volume names
VOLUMES=(
    "veristack_pdf_storage"
    "veristack_vector_data"
    "veristack_metadata_data"
    "veristack_ollama_models"
)

for volume in "${VOLUMES[@]}"; do
    BACKUP_FILE="${BACKUP_PATH}/${volume}.tar.gz"
    
    if [ -f "${BACKUP_FILE}" ]; then
        echo "  Restoring ${volume}..."
        
        # Remove existing volume if it exists
        if docker volume inspect "${volume}" > /dev/null 2>&1; then
            docker volume rm "${volume}" > /dev/null 2>&1 || true
        fi
        
        # Create new volume
        docker volume create "${volume}" > /dev/null
        
        # Restore from backup
        docker run --rm \
            -v "${volume}":/target \
            -v "$(pwd)/${BACKUP_PATH}":/backup:ro \
            alpine sh -c "cd /target && tar xzf /backup/${volume}.tar.gz"
        
        echo -e "  ${GREEN}✓${NC} Restored ${volume}"
    else
        echo -e "  ${YELLOW}Warning: Backup file not found for ${volume}, skipping...${NC}"
    fi
done

echo ""
echo -e "${GREEN}Restore completed!${NC}"
echo ""
echo "You can now start the stack with:"
echo "  docker compose up -d"
