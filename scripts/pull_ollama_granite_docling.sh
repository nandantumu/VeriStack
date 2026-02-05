#!/usr/bin/env bash
# Pull the Granite Docling model into Ollama for VLM PDF parsing.
# Required when using DOCLING_PIPELINE=vlm.

set -e

MODEL_NAME="${OLLAMA_MODEL_NAME:-ibm/granite-docling:258m}"

echo "Pulling Granite Docling model: ${MODEL_NAME}"
echo "This is required when using DOCLING_PIPELINE=vlm for PDF parsing."
echo ""

# Check if running in Docker Compose environment
if command -v docker &> /dev/null && docker compose ps ollama &> /dev/null 2>&1; then
    echo "Detected Docker Compose environment. Pulling model into ollama container..."
    docker compose exec ollama ollama pull "${MODEL_NAME}"
elif command -v ollama &> /dev/null; then
    echo "Using local Ollama installation..."
    ollama pull "${MODEL_NAME}"
else
    echo "ERROR: Neither 'docker compose' with ollama service nor local 'ollama' command found."
    echo ""
    echo "To use VLM pipeline, you need Ollama running with the Granite Docling model."
    echo ""
    echo "Options:"
    echo "  1. Start the stack with: docker compose up -d"
    echo "     Then run: docker compose exec ollama ollama pull ${MODEL_NAME}"
    echo ""
    echo "  2. Install Ollama locally: https://ollama.com/download"
    echo "     Then run: ollama pull ${MODEL_NAME}"
    exit 1
fi

echo ""
echo "✓ Model ${MODEL_NAME} pulled successfully!"
echo ""
echo "To enable VLM pipeline in the worker, set in docker-compose.yml or .env:"
echo "  DOCLING_PIPELINE=vlm"
echo "  DOCLING_VLM_OLLAMA_URL=http://ollama:11434/v1/chat/completions"
echo ""
echo "Then rebuild and restart the worker:"
echo "  docker compose down"
echo "  docker compose up --build -d"
