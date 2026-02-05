-- Migration: Add progress column to ingestion_jobs table
-- Run this if you have an existing database

ALTER TABLE ingestion_jobs 
ADD COLUMN IF NOT EXISTS progress JSONB;
