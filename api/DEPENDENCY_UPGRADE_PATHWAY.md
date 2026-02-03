# Dependency Upgrade Pathway for VeriStack API

This document outlines the recommended pathway to upgrade all dependencies in `pyproject.toml` to their latest versions, driven by `docling` and `fastapi` compatibility requirements.

## Current State

- **Package Manager**: `uv` (version 0.6.1+)
- **Lock File**: `uv.lock`
- **Python Version**: >=3.11
- **Key Drivers**: `docling[asr,vlm]>=2.72.0` (already updated) and `fastapi`

## Pathway Overview

### Step 1: Check Current Versions and Compatibility

First, understand what versions are currently installed vs. what's in `pyproject.toml`:

```bash
cd /home/nandan/SourceCode/VeriStack/api

# Check installed versions
uv pip list

# Check what's in pyproject.toml
cat pyproject.toml | grep -A 20 dependencies
```

### Step 2: Update Core Dependencies (FastAPI Ecosystem)

Since FastAPI is a key driver, update it and its ecosystem first:

```bash
# Update FastAPI to latest
uv add "fastapi@latest"

# Update Uvicorn (ASGI server for FastAPI)
uv add "uvicorn[standard]@latest"

# Update Pydantic (FastAPI's validation library)
uv add "pydantic@latest"
uv add "pydantic-settings@latest"
```

**Note**: FastAPI and Pydantic have tight coupling. Check FastAPI's release notes for compatible Pydantic versions if you encounter issues.

### Step 3: Update Database Dependencies

```bash
# Update SQLAlchemy
uv add "sqlalchemy@latest"

# Update PostgreSQL driver
uv add "psycopg2-binary@latest"
```

### Step 4: Update Other Core Dependencies

```bash
# Update HTTP client (used for embedding service)
uv add "httpx@latest"

# Update async file operations
uv add "aiofiles@latest"

# Update multipart form handling
uv add "python-multipart@latest"

# Update vector database client
uv add "qdrant-client@latest"

# Update tokenization library
uv add "tiktoken@latest"

# Update environment variable management
uv add "python-dotenv@latest"
```

### Step 5: Update Docling-Related Dependencies

Since docling is already updated to `>=2.72.0`, ensure its related dependencies are compatible:

```bash
# Check if deepsearch-toolkit needs updating
uv add "deepsearch-toolkit@latest"
```

**Important**: Docling may have specific version requirements for its dependencies. If you encounter conflicts, check docling's documentation or its `pyproject.toml` on GitHub.

### Step 6: Update Development Dependencies

```bash
# Update testing framework
uv add --dev "pytest@latest"
uv add --dev "pytest-asyncio@latest"
uv add --dev "pytest-mock@latest"
uv add --dev "pytest-cov@latest"
uv add --dev "faker@latest"
```

### Step 7: Resolve All Dependencies

After updating individual packages, regenerate the lock file to ensure all transitive dependencies are resolved:

```bash
# Regenerate lock file with latest compatible versions
uv lock --upgrade
```

This command will:
- Resolve all dependencies to their latest compatible versions
- Update `uv.lock` with the resolved versions
- Respect version constraints in `pyproject.toml`

### Step 8: Sync Environment

Sync your environment with the updated lock file:

```bash
# Sync environment (installs/updates packages)
uv sync
```

### Step 9: Verify Compatibility

Run tests to ensure everything works:

```bash
# Run test suite
uv run pytest

# Check for import errors
uv run python -c "import fastapi; import docling; print('Imports OK')"
```

### Step 10: Test Application

Start the application and verify it runs correctly:

```bash
# Test API startup
uv run uvicorn main:app --host 0.0.0.0 --port 8000
```

## Alternative: Automated Upgrade Approach

If you prefer a more automated approach, you can use `uv lock --upgrade` directly, which will upgrade all dependencies within their version constraints:

```bash
# Upgrade all dependencies to latest compatible versions
uv lock --upgrade

# Sync environment
uv sync

# Run tests
uv run pytest
```

However, this approach may not update packages that have pinned versions (e.g., `==0.128.0`). For those, you'll need to use `uv add` with `@latest` as shown in Steps 2-6.

## Compatibility Considerations

### FastAPI + Pydantic Compatibility

- FastAPI 0.115+ requires Pydantic v2.7.0+
- Check [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/) for Pydantic compatibility
- Your current constraint `pydantic>=2.7.0` is good, but consider pinning to a specific version after testing

### Docling Compatibility

- Docling 2.72.0+ may have specific requirements for:
  - `deepsearch-toolkit`
  - PyTorch (if used)
  - Other ML/AI dependencies
- Check docling's documentation or GitHub for dependency requirements

### SQLAlchemy 2.0+

- SQLAlchemy 2.0+ has breaking changes from 1.x
- Ensure your code uses SQLAlchemy 2.0 patterns
- `psycopg2-binary` should be compatible with SQLAlchemy 2.0

## Troubleshooting

### If `uv lock --upgrade` fails:

1. Check for conflicting version requirements
2. Review error messages for specific package conflicts
3. Temporarily relax version constraints, upgrade, then re-pin

### If tests fail after upgrade:

1. Check changelogs for breaking changes
2. Review deprecation warnings
3. Update code to match new API patterns

### If docling import fails:

1. Verify docling extras are installed: `uv add "docling[asr,vlm]@latest"`
2. Check docling's dependency requirements
3. Ensure all system dependencies are installed (e.g., CUDA for GPU features)

## Recommended Workflow Summary

1. **Update FastAPI ecosystem first** (fastapi, uvicorn, pydantic)
2. **Update database dependencies** (sqlalchemy, psycopg2-binary)
3. **Update other core dependencies** (httpx, aiofiles, etc.)
4. **Update docling-related packages** (deepsearch-toolkit)
5. **Update dev dependencies**
6. **Run `uv lock --upgrade`** to resolve all transitive dependencies
7. **Run `uv sync`** to update environment
8. **Run tests** to verify compatibility
9. **Test application** manually
10. **Rebuild Docker containers** (per workspace rules)

## Docker Rebuild

After updating dependencies, rebuild Docker containers as per workspace rules:

```bash
cd /home/nandan/SourceCode/VeriStack
docker compose down
docker compose up --build -d
```

This ensures the Docker containers use the updated dependencies.

## Version Pinning Strategy

After upgrading and testing, consider:

- **Pinning major packages** to specific versions for stability (e.g., `fastapi==0.115.0`)
- **Using compatible release constraints** for transitive dependencies (e.g., `pydantic>=2.7.0,<3.0.0`)
- **Documenting known compatibility** in comments or README

## Next Steps

1. Follow the pathway above, starting with Step 1
2. Test thoroughly after each major dependency group
3. Commit changes incrementally if possible
4. Document any breaking changes or required code updates
