-- Migration script to add metadata fields to existing documents table
-- Run this if you have an existing database that needs to be updated

-- Add new columns if they don't exist
DO $$ 
BEGIN
    -- Add title column
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name='documents' AND column_name='title') THEN
        ALTER TABLE documents ADD COLUMN title TEXT;
    END IF;
    
    -- Add authors column
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name='documents' AND column_name='authors') THEN
        ALTER TABLE documents ADD COLUMN authors JSONB;
    END IF;
    
    -- Add venue column
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name='documents' AND column_name='venue') THEN
        ALTER TABLE documents ADD COLUMN venue VARCHAR(255);
    END IF;
    
    -- Add publication_month column
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name='documents' AND column_name='publication_month') THEN
        ALTER TABLE documents ADD COLUMN publication_month INTEGER;
    END IF;
    
    -- Add publication_year column
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name='documents' AND column_name='publication_year') THEN
        ALTER TABLE documents ADD COLUMN publication_year INTEGER;
    END IF;
    
    -- Add tags column
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name='documents' AND column_name='tags') THEN
        ALTER TABLE documents ADD COLUMN tags JSONB DEFAULT '[]'::jsonb;
    END IF;
END $$;

-- Create indexes if they don't exist
CREATE INDEX IF NOT EXISTS idx_documents_tags ON documents USING GIN(tags);
CREATE INDEX IF NOT EXISTS idx_documents_venue ON documents(venue);
CREATE INDEX IF NOT EXISTS idx_documents_year ON documents(publication_year);
