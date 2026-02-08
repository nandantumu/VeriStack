"""Ingestion worker that processes PDF jobs."""

import logging
import os
import sys
import time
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
    # Configure logging so ingestion.pdf_extractor and processor logs are visible (e.g. "Parsing PDF ...")
    log_level = getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    log = logging.getLogger(__name__)

    # Configuration from environment
    # Build QDRANT_URL from QDRANT_HOST and QDRANT_PORT when not set (match api/main.py and docker-compose)
    qdrant_url = os.getenv("QDRANT_URL")
    if not qdrant_url:
        qdrant_host = os.getenv("QDRANT_HOST", "localhost")
        qdrant_port = os.getenv("QDRANT_PORT", "6333")
        qdrant_url = f"http://{qdrant_host}:{qdrant_port}"
    # Match API/main: docker-compose sets EMBED_SERVICE_URL
    embed_url = os.getenv(
        "EMBED_SERVICE_URL", os.getenv("EMBED_URL", "http://localhost:8080")
    )
    pdf_storage_path = os.getenv("PDF_STORAGE_PATH", "/data/pdfs")
    markdown_storage_path = os.getenv("MARKDOWN_STORAGE_PATH", "/data/markdown")
    collection_name = os.getenv("QDRANT_COLLECTION_NAME", "documents")
    poll_interval = int(os.getenv("WORKER_POLL_INTERVAL", "5"))
    stale_after_seconds = int(
        os.getenv("WORKER_JOB_STALE_AFTER_SECONDS", "300")
    )  # 5 minutes

    # Initialize clients
    qdrant_client = QdrantClient(url=qdrant_url)

    log.info(
        "Worker started. Polling every %s seconds. Qdrant=%s Embed=%s PDF storage=%s Markdown storage=%s",
        poll_interval,
        qdrant_url,
        embed_url,
        pdf_storage_path,
        markdown_storage_path,
    )

    while True:
        try:
            db: Session = SessionLocal()

            try:
                # Requeue stale jobs (worker crashes, etc.)
                requeued = _requeue_stale_jobs(
                    db, stale_after_seconds=stale_after_seconds
                )
                if requeued:
                    log.info("Requeued %s stale job(s)", requeued)

                # Claim and process a single job at a time (safe with multiple workers)
                job = _claim_next_job(db)
                if not job:
                    db.close()
                    time.sleep(poll_interval)
                    continue

                log.info(
                    "Processing job %s for document %s (attempt %s/%s)",
                    job.id,
                    job.document_id,
                    job.attempts,
                    job.max_attempts,
                )

                processor = IngestionProcessor(
                    db=db,
                    qdrant_client=qdrant_client,
                    embed_url=embed_url,
                    pdf_storage_path=pdf_storage_path,
                    markdown_storage_path=markdown_storage_path,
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
                        log.warning(
                            "Job %s failed; requeued for retry (%s/%s): %s",
                            job.id,
                            job.attempts,
                            job.max_attempts,
                            result["error"],
                        )
                    else:
                        # Keep 'failed' set by processor; ensure heartbeat cleared
                        job.heartbeat_at = None
                        db.commit()
                        log.warning(
                            "Job %s failed; no retries left (%s/%s): %s",
                            job.id,
                            job.attempts,
                            job.max_attempts,
                            result["error"],
                        )
                else:
                    log.info(
                        "Successfully processed document %s: %s chunks",
                        job.document_id,
                        result["chunks_created"],
                    )

            except Exception as e:
                log.exception("Error processing jobs: %s", e)
                db.rollback()
            finally:
                db.close()

            time.sleep(poll_interval)

        except KeyboardInterrupt:
            log.info("Worker shutting down...")
            break
        except Exception as e:
            log.exception("Fatal error: %s", e)
            time.sleep(poll_interval)


if __name__ == "__main__":
    main()
