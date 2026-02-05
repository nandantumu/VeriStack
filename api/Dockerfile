FROM python:3.11-slim

WORKDIR /app

# Install system dependencies (ghostscript for PDF normalization; qpdf for splitting)
RUN apt-get update && apt-get install -y \
    curl \
    ghostscript \
    qpdf \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN pip install uv

# Copy project metadata and lockfile (if present)
COPY pyproject.toml .
COPY uv.lock ./

# Install Python dependencies with uv (no dev deps, no install of this project)
RUN uv sync --no-dev --no-install-project

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Run via uv so the venv is used
CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
