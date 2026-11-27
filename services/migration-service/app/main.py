import os
from datetime import datetime
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
import grpc

from app.database import Base, engine, get_db
from app.models import MigrationJob
from app.circuit_breaker import analyze_with_fallback, get_breaker_state
from app.transformer import apply_transformations
from app.publisher import publish_migration_event
from app.grpc_client import fetch_abap_object_via_grpc

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Migration Service", version="1.0.0")


class MigrateRequest(BaseModel):
    object_id: int


class JobResponse(BaseModel):
    id: int
    object_id: int
    object_name: str
    original_code: str
    migrated_code: Optional[str]
    status: str
    findings_count: int
    analysis_fallback: bool
    error_message: Optional[str]

    class Config:
        from_attributes = True


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "migration-service",
        "circuit_breaker": get_breaker_state()
    }


@app.get("/circuit-breaker/status")
def circuit_breaker_status():
    return get_breaker_state()


@app.post("/migrate", response_model=JobResponse, status_code=201)
def migrate(payload: MigrateRequest, db: Session = Depends(get_db)):
    # Step 1: Fetch ABAP object via gRPC (binary protocol, strongly typed)
    try:
        abap_object = fetch_abap_object_via_grpc(payload.object_id)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.NOT_FOUND:
            raise HTTPException(status_code=404, detail=f"Object {payload.object_id} not found")
        raise HTTPException(status_code=503, detail=f"Code Fetch Service unavailable via gRPC: {e.details()}")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Code Fetch Service unavailable: {str(e)}")

    # Create job record
    job = MigrationJob(
        object_id=payload.object_id,
        object_name=abap_object["object_name"],
        original_code=abap_object["source_code"],
        status="IN_PROGRESS"
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        # Step 2: Analyze via Analysis Service REST (with circuit breaker)
        analysis = analyze_with_fallback(
            object_id=payload.object_id,
            object_name=abap_object["object_name"],
            source_code=abap_object["source_code"]
        )

        # Step 3: Apply automated transformations
        migrated_code, change_log = apply_transformations(abap_object["source_code"])

        # Step 4: Update job with result
        job.migrated_code = migrated_code
        job.findings_count = analysis.get("findings_count", 0)
        job.analysis_fallback = analysis.get("fallback", False)
        job.status = "COMPLETED"
        job.completed_at = datetime.utcnow()
        db.commit()
        db.refresh(job)

        # Step 5: Publish event to RabbitMQ (async, non-blocking)
        publish_migration_event(
            job_id=job.id,
            object_name=job.object_name,
            status="COMPLETED",
            findings_count=job.findings_count
        )

    except Exception as e:
        job.status = "FAILED"
        job.error_message = str(e)
        job.completed_at = datetime.utcnow()
        db.commit()
        db.refresh(job)
        publish_migration_event(job_id=job.id, object_name=job.object_name, status="FAILED")

    return job


@app.get("/jobs", response_model=List[JobResponse])
def list_jobs(db: Session = Depends(get_db)):
    return db.query(MigrationJob).all()


@app.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(MigrationJob).filter(MigrationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
