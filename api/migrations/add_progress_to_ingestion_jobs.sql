-- Migration: Add progress column to ingestion_jobs table
-- Run this if you have an existing database

ALTER TABLE ingestion_jobs 
ADD COLUMN IF NOT EXISTS progress JSONB;

ALTER TABLE ingestion_jobs
ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0;

ALTER TABLE ingestion_jobs
ADD COLUMN IF NOT EXISTS max_attempts INTEGER NOT NULL DEFAULT 3;

ALTER TABLE ingestion_jobs
ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMP WITH TIME ZONE;
