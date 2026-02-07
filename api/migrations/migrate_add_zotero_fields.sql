-- Migration: Add Zotero integration fields and enhanced metadata
-- Created: 2026-02-05

-- Add Zotero-specific fields for tracking library items
ALTER TABLE documents ADD COLUMN IF NOT EXISTS zotero_key VARCHAR(255);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS zotero_library_id VARCHAR(255);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS zotero_version INTEGER;

-- Add enhanced bibliographic metadata
ALTER TABLE documents ADD COLUMN IF NOT EXISTS doi VARCHAR(255);
ALTER TABLE documents ADD COLUMN IF NOT EXISTS abstract TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS item_type VARCHAR(100);

-- Create unique index on zotero_key for deduplication
-- Allows NULL values (for non-Zotero documents)
CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_zotero_key_unique 
ON documents(zotero_key) 
WHERE zotero_key IS NOT NULL;

-- Create index for DOI lookups
CREATE INDEX IF NOT EXISTS idx_documents_doi ON documents(doi);

-- Create index for item type filtering
CREATE INDEX IF NOT EXISTS idx_documents_item_type ON documents(item_type);

-- Add comment to document table
COMMENT ON COLUMN documents.zotero_key IS 'Unique Zotero item key for tracking library items';
COMMENT ON COLUMN documents.zotero_library_id IS 'Zotero library ID (user or group)';
COMMENT ON COLUMN documents.zotero_version IS 'Zotero item version number for sync tracking';
COMMENT ON COLUMN documents.doi IS 'Digital Object Identifier';
COMMENT ON COLUMN documents.abstract IS 'Document abstract or summary';
COMMENT ON COLUMN documents.item_type IS 'Zotero item type (e.g., journalArticle, conferencePaper)';
