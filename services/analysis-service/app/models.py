from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, JSON
from sqlalchemy.sql import func
from app.database import Base

class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id = Column(Integer, primary_key=True, index=True)
    object_id = Column(Integer, nullable=False, index=True)
    object_name = Column(String(100), nullable=False)
    findings = Column(JSON, default=[])
    severity = Column(String(10), default="CLEAN")
    s4hana_compatible = Column(Boolean, default=True)
    findings_count = Column(Integer, default=0)
    analyzed_at = Column(DateTime(timezone=True), server_default=func.now())
