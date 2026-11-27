from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from app.database import Base, engine, get_db
from app.models import Notification
from app.consumer import start_consumer_thread

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Notification Service", version="1.0.0")


@app.on_event("startup")
def startup():
    start_consumer_thread()


class NotificationResponse(BaseModel):
    id: int
    job_id: int
    object_name: str
    event_type: str
    status: str
    message: str
    findings_count: int

    class Config:
        from_attributes = True


@app.get("/health")
def health():
    return {"status": "healthy", "service": "notification-service"}


@app.get("/notifications", response_model=List[NotificationResponse])
def list_notifications(db: Session = Depends(get_db)):
    return db.query(Notification).order_by(Notification.received_at.desc()).all()


@app.get("/notifications/{notification_id}", response_model=NotificationResponse)
def get_notification(notification_id: int, db: Session = Depends(get_db)):
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    return notif


@app.get("/notifications/job/{job_id}", response_model=List[NotificationResponse])
def get_by_job(job_id: int, db: Session = Depends(get_db)):
    return db.query(Notification).filter(Notification.job_id == job_id).all()
