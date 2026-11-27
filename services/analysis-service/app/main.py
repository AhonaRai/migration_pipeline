from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from app.database import Base, engine, get_db
from app.models import AnalysisResult
from app.atc_rules import run_atc_checks

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Analysis Service", version="1.0.0")


class AnalyzeRequest(BaseModel):
    object_id: int
    object_name: str
    source_code: str


class AnalysisResponse(BaseModel):
    id: int
    object_id: int
    object_name: str
    findings: list
    severity: str
    s4hana_compatible: bool
    findings_count: int

    class Config:
        from_attributes = True


@app.get("/health")
def health():
    return {"status": "healthy", "service": "analysis-service"}


@app.post("/analyze", response_model=AnalysisResponse, status_code=201)
def analyze(payload: AnalyzeRequest, db: Session = Depends(get_db)):
    result = run_atc_checks(payload.source_code)

    record = AnalysisResult(
        object_id=payload.object_id,
        object_name=payload.object_name,
        findings=result["findings"],
        severity=result["severity"],
        s4hana_compatible=result["s4hana_compatible"],
        findings_count=result["findings_count"]
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@app.get("/findings", response_model=List[AnalysisResponse])
def list_findings(db: Session = Depends(get_db)):
    return db.query(AnalysisResult).all()


@app.get("/findings/{object_id}", response_model=AnalysisResponse)
def get_findings(object_id: int, db: Session = Depends(get_db)):
    result = db.query(AnalysisResult).filter(
        AnalysisResult.object_id == object_id
    ).order_by(AnalysisResult.id.desc()).first()
    if not result:
        raise HTTPException(status_code=404, detail="No analysis found for this object")
    return result
