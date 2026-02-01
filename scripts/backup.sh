#!/bin/bash
# Backup script for VeriStack volumes

set -e

# Configuration
BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_PATH="${BACKUP_DIR}/veristack_backup_${TIMESTAMP}"

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}VeriStack Backup Script${NC}"
echo "================================"
echo ""

# Create backup directory
mkdir -p "${BACKUP_PATH}"

# Get volume names from docker-compose
VOLUMES=(
    "veristack_pdf_storage"
    "veristack_vector_data"
    "veristack_metadata_data"
    "veristack_ollama_models"
)

echo -e "${YELLOW}Stopping containers...${NC}"
docker compose down

echo ""
echo -e "${YELLOW}Backing up volumes...${NC}"

for volume in "${VOLUMES[@]}"; do
    if docker volume inspect "${volume}" > /dev/null 2>&1; then
        echo "  Backing up ${volume}..."
        docker run --rm \
            -v "${volume}":/source:ro \
            -v "$(pwd)/${BACKUP_PATH}":/backup \
            alpine tar czf "/backup/${volume}.tar.gz" -C /source .
    else
        echo -e "  ${YELLOW}Warning: Volume ${volume} does not exist, skipping...${NC}"
    fi
done

echo ""
echo -e "${GREEN}Backup completed!${NC}"
echo "Backup location: ${BACKUP_PATH}"
echo ""
echo "To restore, run:"
echo "  ./scripts/restore.sh ${BACKUP_PATH}"
