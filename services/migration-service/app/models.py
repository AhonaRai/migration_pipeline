from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from sqlalchemy.sql import func
from app.database import Base

class MigrationJob(Base):
    __tablename__ = "migration_jobs"

    id = Column(Integer, primary_key=True, index=True)
    object_id = Column(Integer, nullable=False, index=True)
    object_name = Column(String(100), nullable=False)
    original_code = Column(Text, nullable=False)
    migrated_code = Column(Text, nullable=True)
    status = Column(String(20), default="PENDING")
    findings_count = Column(Integer, default=0)
    analysis_fallback = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
