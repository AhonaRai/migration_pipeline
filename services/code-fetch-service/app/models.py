from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func
from app.database import Base

class ABAPObject(Base):
    __tablename__ = "abap_objects"

    id = Column(Integer, primary_key=True, index=True)
    object_name = Column(String(100), unique=True, index=True, nullable=False)
    object_type = Column(String(50), nullable=False)
    source_code = Column(Text, nullable=False)
    status = Column(String(20), default="FETCHED")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
