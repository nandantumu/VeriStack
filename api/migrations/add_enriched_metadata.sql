-- Migration: Add enriched_metadata column to chunks table
-- This migration adds support for storing enriched content metadata (code, formulas, pictures)

-- Add enriched_metadata column if it doesn't exist
DO $$ 
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'chunks' AND column_name = 'enriched_metadata'
    ) THEN
        ALTER TABLE chunks ADD COLUMN enriched_metadata JSONB;
        RAISE NOTICE 'Added enriched_metadata column to chunks table';
    ELSE
        RAISE NOTICE 'enriched_metadata column already exists';
    END IF;
END $$;

-- Create index on enriched_metadata for better query performance
CREATE INDEX IF NOT EXISTS idx_chunks_enriched_metadata ON chunks USING GIN(enriched_metadata);
