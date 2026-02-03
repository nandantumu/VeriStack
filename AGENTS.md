# Agent guidelines for VeriStack

This document helps AI agents and contributors keep the repo consistent and correctly reflect changes.

## Docker Compose: applying your changes

**After changing any code, config, or Dockerfiles used by the stack, you must rebuild and recreate containers so running services use the new version.**

1. From the repo root, run:
   ```bash
   docker compose down
   docker compose up --build -d
   ```
2. Use `docker compose up --build` (with `-d` for detached) so that:
   - Images are rebuilt from current Dockerfiles and source.
   - New containers are created from the updated images.
   - Dependencies and application code changes are reflected in the running stack.

**When to do this:** After editing anything under `api/`, `embed/`, or `web/` (including `Dockerfile`, `requirements.txt`, or application code), or after changing `docker-compose.yml` or other compose-related config. If in doubt, run the two commands above.

**Do not** assume that a simple `docker compose restart` or `docker compose up -d` without `--build` is enough after code or image changes; that will not pick up new image builds.

## Documentation and dependencies

- **Check official docs** for any package, library, or service you add or change (e.g. FastAPI, Streamlit, SQLAlchemy, Qdrant, Ollama, sentence-transformers, Docling, Docker/NVIDIA Container Toolkit). Prefer the official source over generic tutorials when resolving API usage, configuration, or compatibility.
- **Pin versions** where it matters: keep `requirements.txt` and any other dependency files with explicit or bounded versions so the stack stays reproducible.
- When fixing errors or deprecation warnings, verify the recommended approach in the package’s official documentation or changelog before changing code.

## Repo layout (quick reference)

- `api/` – Backend API, ingestion worker code, RAG, DB models.
- `embed/` – Embedding and reranking service.
- `web/` – Streamlit UI.
- `docker-compose.yml` – Service definitions; GPU is enabled for `ollama`, `embed`, and `worker`.
- `scripts/` – Backup/restore and other operational scripts.

Following these guidelines helps ensure that agent-made changes are actually reflected in the running repo and aligned with official package behavior.
