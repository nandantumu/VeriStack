"""Ingestion worker that processes PDF jobs."""

import os
import time
import sys
from sqlalchemy.orm import Session
from qdrant_client import QdrantClient
from models.db_session import SessionLocal, engine
from models.database import Document, IngestionJob
from ingestion.processor import IngestionProcessor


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
                # Find pending jobs
                pending_jobs = db.query(IngestionJob).filter(
                    IngestionJob.status == "pending"
                ).all()
                
                if not pending_jobs:
                    db.close()
                    time.sleep(poll_interval)
                    continue
                
                # Process each job
                for job in pending_jobs:
                    print(f"Processing job {job.id} for document {job.document_id}")
                    
                    processor = IngestionProcessor(
                        db=db,
                        qdrant_client=qdrant_client,
                        embed_url=embed_url,
                        pdf_storage_path=pdf_storage_path,
                        collection_name=collection_name
                    )
                    
                    result = processor.process_document(job.document_id)
                    
                    if result["success"]:
                        print(f"Successfully processed document {job.document_id}: {result['chunks_created']} chunks")
                    else:
                        print(f"Failed to process document {job.document_id}: {result['error']}")
                
                db.commit()
                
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
