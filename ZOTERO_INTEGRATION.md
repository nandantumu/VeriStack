# Zotero Integration

This document describes the Zotero library integration feature in VeriStack, which allows users to search and import papers directly from their Zotero library.

## Overview

The Zotero integration enables:
- **Search**: Search your Zotero library from within VeriStack
- **Metadata Import**: Automatically populate document metadata (title, authors, venue, year, DOI, abstract, etc.)
- **PDF Import**: Download and import PDFs from Zotero attachments
- **Duplicate Detection**: Prevent re-importing the same document
- **Batch Import**: Select and import multiple papers at once
- **Metadata Updates**: Update existing document metadata from Zotero

## Setup

### 1. Get Zotero API Credentials

1. Visit https://www.zotero.org/settings/keys
2. Create a new API key with at least "Read" permissions for your library
3. Note your **User ID** (found at https://www.zotero.org/settings/keys or in your profile URL)

### 2. Configure Zotero Credentials

**Option A: Using the setup script (Recommended)**

Run the interactive setup script:

```bash
./scripts/setup_zotero.sh
```

This will:
- Prompt for your API key and library ID
- Create secret files in `secrets/` directory
- Update your `.env` file with the library type

**Option B: Manual setup**

Create the secrets directory and files:

```bash
mkdir -p secrets
echo "YOUR_API_KEY_HERE" > secrets/zotero_api_key.secret
echo "YOUR_LIBRARY_ID_HERE" > secrets/zotero_library_id.secret
```

Update `.env` (or create it from `.env.example`):

```bash
ZOTERO_LIBRARY_TYPE=user  # or 'group' for group libraries
```

**For group libraries:**
- Set `ZOTERO_LIBRARY_TYPE=group` in `.env`
- Use the group ID in `secrets/zotero_library_id.secret` (found in the group's URL)

### 3. Rebuild and Restart Services

After configuring the environment variables:

```bash
docker compose down
docker compose up --build -d
```

This rebuilds the API container with the new dependencies and environment variables.

## Usage

### Web UI

1. Navigate to the **Documents** page
2. Click **"Show Zotero Library"** below the upload section
3. **Search** your library using the search bar (or leave blank to browse all items)
4. **Select** papers you want to import using the checkboxes
5. Click **"Import Selected"** to download PDFs and start processing

The table shows:
- **Title, Authors, Year, Venue**: Bibliographic metadata
- **Status**: 
  - "Available" - Can be imported
  - "In VeriStack" - Already imported (checkbox disabled)
  - "No PDF" - No PDF attachment in Zotero (checkbox disabled)

### API Endpoints

#### Search Library
```bash
GET /zotero/search?query=machine+learning&limit=50
```

Returns list of Zotero items with metadata and VeriStack status.

#### Get Single Item
```bash
GET /zotero/items/{item_key}
```

#### Import Single Item
```bash
POST /zotero/import/{item_key}?update_if_exists=false
```

#### Batch Import
```bash
POST /zotero/import/batch
Content-Type: application/json

{
  "item_keys": ["ABC123", "DEF456"],
  "update_if_exists": false
}
```

## Enhanced Metadata Schema

The Zotero integration adds the following fields to the `documents` table:

### Zotero Tracking Fields
- `zotero_key` (VARCHAR 255): Unique Zotero item key
- `zotero_library_id` (VARCHAR 255): Library ID (user or group)
- `zotero_version` (INTEGER): Item version for sync tracking

### Enhanced Bibliographic Fields
- `doi` (VARCHAR 255): Digital Object Identifier
- `abstract` (TEXT): Document abstract/summary
- `item_type` (VARCHAR 100): Zotero item type (e.g., "journalArticle", "conferencePaper")

**Database Migration:** Run `/api/migrations/migrate_add_zotero_fields.sql` to add these fields to existing databases.

## Features

### Duplicate Detection

When importing a Zotero item:
1. **Already Exists**: If `zotero_key` matches an existing document, import is blocked
2. **Update Option**: Set `update_if_exists=true` to update metadata from Zotero instead

This prevents duplicate imports while allowing metadata refresh from Zotero.

### Multi-Select Import

1. Search or browse your Zotero library
2. Check multiple items in the table
3. Click "Import Selected" to batch import
4. Progress is tracked individually for each document

### Metadata Mapping

Zotero → VeriStack:
- `title` → `title`
- `creators` (authors) → `authors` (JSONB array)
- `publicationTitle` → `venue`
- `date` → `publication_year` (extracted)
- `DOI` → `doi`
- `abstractNote` → `abstract`
- `itemType` → `item_type`
- `tags` → `tags` (JSONB array)

## Architecture

### Backend Components

1. **`api/services/zotero_service.py`**: Zotero API client using `pyzotero`
   - Search library
   - Retrieve metadata
   - Download PDF attachments

2. **`api/main.py`**: REST API endpoints
   - `/zotero/search`: Search library
   - `/zotero/items/{key}`: Get item metadata
   - `/zotero/import/{key}`: Import single item
   - `/zotero/import/batch`: Batch import

3. **`api/models/database.py`**: Extended Document model with Zotero fields

4. **`api/models/schemas.py`**: Pydantic schemas for API responses

### Frontend Components

1. **`web/src/lib/api/zotero.ts`**: TypeScript API client
   - `searchZoteroLibrary()`
   - `importZoteroItem()`
   - `importZoteroItemsBatch()`

2. **`web/src/routes/documents/+page.svelte`**: UI component
   - Collapsible Zotero section
   - Search interface
   - Multi-select table
   - Import progress tracking

## Workflow

1. **User searches** Zotero library via UI
2. **Frontend calls** `/zotero/search` API endpoint
3. **Backend queries** Zotero API using `pyzotero`
4. **Results returned** with metadata + VeriStack existence check
5. **User selects** items and clicks "Import Selected"
6. **Frontend calls** `/zotero/import/batch` with item keys
7. **Backend for each item:**
   - Checks for duplicates
   - Downloads PDF from Zotero
   - Creates `Document` record with metadata
   - Creates `IngestionJob` for processing
8. **Worker processes** the document (PDF parsing, chunking, embedding)
9. **Frontend polls** progress and updates UI

## Troubleshooting

### "Zotero service not configured"
- Ensure secrets files exist: `secrets/zotero_api_key.secret` and `secrets/zotero_library_id.secret`
- Files should contain only the credentials with no extra whitespace
- Rebuild API container: `docker compose up --build -d api`

### "Invalid Authorization header format"
- Check that secret files don't have extra newlines or whitespace
- Verify API key is valid at https://www.zotero.org/settings/keys
- Make sure files contain actual values, not file paths

### "No PDF attachment found"
- Zotero item doesn't have a PDF attachment
- Add PDF to item in Zotero desktop app and try again

### Import fails silently
- Check API logs: `docker compose logs api`
- Check worker logs: `docker compose logs worker`
- Verify Zotero API key has read permissions

### Duplicate imports
- Documents with same `zotero_key` are blocked
- Use `update_if_exists=true` to update metadata instead

## Limitations

- Only imports items with PDF attachments
- Does not sync updates from Zotero automatically (manual re-import required)
- Group libraries require group ID and appropriate permissions
- Large PDFs may take time to download (30s timeout)

## Future Enhancements

- [ ] Automatic periodic sync from Zotero
- [ ] Import from Zotero collections/tags
- [ ] Export VeriStack annotations back to Zotero
- [ ] Support for linked files (not just attached PDFs)
- [ ] Zotero citation integration in chat responses
