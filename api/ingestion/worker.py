"""Ingestion worker that processes PDF jobs."""

import os
import time
import sys
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_
from qdrant_client import QdrantClient
from models.db_session import SessionLocal, engine
from models.database import Document, IngestionJob
from ingestion.processor import IngestionProcessor


def _requeue_stale_jobs(db: Session, stale_after_seconds: int) -> int:
    """
    Requeue jobs that are stuck in 'processing' (e.g., worker crashed) by moving them back to 'pending'
    if their heartbeat is too old and they still have retry budget.
    """
    cutoff = datetime.utcnow() - timedelta(seconds=stale_after_seconds)
    stale_jobs = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.status == "processing",
            IngestionJob.heartbeat_at.isnot(None),
            IngestionJob.heartbeat_at < cutoff,
            IngestionJob.attempts < IngestionJob.max_attempts,
        )
        .all()
    )

    for job in stale_jobs:
        job.status = "pending"
        job.error_message = (
            (job.error_message + "\n") if job.error_message else ""
        ) + f"Requeued after stale heartbeat at {job.heartbeat_at}"
        job.heartbeat_at = None
        # Keep started_at for audit; do not clear attempts

    if stale_jobs:
        db.commit()
    return len(stale_jobs)


def _claim_next_job(db: Session) -> IngestionJob | None:
    """
    Atomically claim a single pending job using row-level locking (SKIP LOCKED),
    so multiple workers can run safely.
    """
    job = (
        db.query(IngestionJob)
        .filter(IngestionJob.status == "pending")
        .order_by(IngestionJob.created_at.asc())
        .with_for_update(skip_locked=True)
        .first()
    )
    if not job:
        return None

    job.status = "processing"
    job.started_at = job.started_at or datetime.utcnow()
    job.heartbeat_at = datetime.utcnow()
    job.attempts = (job.attempts or 0) + 1
    db.commit()
    db.refresh(job)
    return job


def main():
    """Main worker loop."""
    # Configuration from environment
    # Build QDRANT_URL from QDRANT_HOST and QDRANT_PORT when not set (match api/main.py and docker-compose)
    qdrant_url = os.getenv("QDRANT_URL")
    if not qdrant_url:
        qdrant_host = os.getenv("QDRANT_HOST", "localhost")
        qdrant_port = os.getenv("QDRANT_PORT", "6333")
        qdrant_url = f"http://{qdrant_host}:{qdrant_port}"
    # Match API/main: docker-compose sets EMBED_SERVICE_URL
    embed_url = os.getenv("EMBED_SERVICE_URL", os.getenv("EMBED_URL", "http://localhost:8080"))
    pdf_storage_path = os.getenv("PDF_STORAGE_PATH", "/data/pdfs")
    collection_name = os.getenv("QDRANT_COLLECTION_NAME", "documents")
    poll_interval = int(os.getenv("WORKER_POLL_INTERVAL", "5"))
    stale_after_seconds = int(os.getenv("WORKER_JOB_STALE_AFTER_SECONDS", "300"))  # 5 minutes

    # Initialize clients
    qdrant_client = QdrantClient(url=qdrant_url)
    
    print(f"Worker started. Polling every {poll_interval} seconds...")
    print(f"Qdrant: {qdrant_url}")
    print(f"Embed service: {embed_url}")
    print(f"PDF storage: {pdf_storage_path}")
    
    while True:
        try:
            db: Session = SessionLocal()
            
            try:
                # Requeue stale jobs (worker crashes, etc.)
                requeued = _requeue_stale_jobs(db, stale_after_seconds=stale_after_seconds)
                if requeued:
                    print(f"Requeued {requeued} stale job(s)")

                # Claim and process a single job at a time (safe with multiple workers)
                job = _claim_next_job(db)
                if not job:
                    db.close()
                    time.sleep(poll_interval)
                    continue

                print(
                    f"Processing job {job.id} for document {job.document_id} (attempt {job.attempts}/{job.max_attempts})"
                )

                processor = IngestionProcessor(
                    db=db,
                    qdrant_client=qdrant_client,
                    embed_url=embed_url,
                    pdf_storage_path=pdf_storage_path,
                    collection_name=collection_name,
                )

                result = processor.process_document(job.document_id)

                # If processor reported failure, decide retry vs dead-letter
                if not result["success"]:
                    # Refresh to get latest attempts/max_attempts
                    db.refresh(job)
                    if job.attempts < job.max_attempts:
                        job.status = "pending"
                        job.heartbeat_at = None
                        job.error_message = result["error"]
                        db.commit()
                        print(
                            f"Job {job.id} failed; requeued for retry ({job.attempts}/{job.max_attempts}): {result['error']}"
                        )
                    else:
                        # Keep 'failed' set by processor; ensure heartbeat cleared
                        job.heartbeat_at = None
                        db.commit()
                        print(
                            f"Job {job.id} failed; no retries left ({job.attempts}/{job.max_attempts}): {result['error']}"
                        )
                else:
                    print(
                        f"Successfully processed document {job.document_id}: {result['chunks_created']} chunks"
                    )
                
            except Exception as e:
                print(f"Error processing jobs: {e}", file=sys.stderr)
                db.rollback()
            finally:
                db.close()
            
            time.sleep(poll_interval)
            
        except KeyboardInterrupt:
            print("\nWorker shutting down...")
            break
        except Exception as e:
            print(f"Fatal error: {e}", file=sys.stderr)
            time.sleep(poll_interval)


if __name__ == "__main__":
    main()
