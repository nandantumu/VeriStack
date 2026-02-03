#!/bin/bash
# Quick setup script for VeriStack

set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}VeriStack Setup${NC}"
echo "================"
echo ""

# Check Docker
if ! command -v docker &> /dev/null; then
    echo -e "${YELLOW}Error: Docker is not installed${NC}"
    exit 1
fi

if ! command -v docker compose &> /dev/null && ! command -v docker-compose &> /dev/null; then
    echo -e "${YELLOW}Error: Docker Compose is not installed${NC}"
    exit 1
fi

echo -e "${GREEN}✓${NC} Docker found"
echo ""

# Ask for LLM model
echo "Which LLM model would you like to use?"
echo "  1) qwen3:14b (default, requires 16GB+ RAM)"
echo "  2) llama3.2:3b (good for CPU or limited RAM)"
echo "  3) mistral:7b (alternative 7B model)"
echo "  4) qwen3-vl:30b (thinking model with high context, requires 32GB+ RAM)"
echo "  5) Custom (enter model name)"
read -p "Choice [1-4] (default: 1): " model_choice

case $model_choice in
    1)
        MODEL="qwen3:14b"
        ;;
    2)
        MODEL="llama3.2:3b"
        ;;
    3)
        MODEL="mistral:7b"
        ;;
    4)
        MODEL="qwen3-vl:30b"
        ;;
    5)
        read -p "Enter model name (e.g., qwen3:14b): " MODEL
        ;;
    *)
        MODEL="qwen3:14b"
        ;;
esac

echo ""
echo -e "${YELLOW}Starting services...${NC}"
echo ""

# Start services
docker compose up -d

echo ""
echo -e "${GREEN}Waiting for services to be healthy...${NC}"
sleep 10

# Check health
echo ""
echo -e "${YELLOW}Checking service health...${NC}"
if docker compose ps | grep -q "unhealthy"; then
    echo -e "${YELLOW}Some services may still be starting. This is normal.${NC}"
else
    echo -e "${GREEN}✓${NC} Services are starting up"
fi

echo ""
echo -e "${YELLOW}Pulling LLM model: ${MODEL}${NC}"
echo "This may take several minutes depending on your internet connection..."
docker exec veristack_ollama ollama pull "${MODEL}"

echo ""
echo -e "${GREEN}Setup complete!${NC}"
echo ""
echo "Access the web UI at: http://localhost:8501"
echo ""
echo "To view logs: docker compose logs -f"
echo "To stop: docker compose down"
echo ""
