from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from app.database import Base, engine, get_db
from app.models import ABAPObject
from app.seed_data import SAMPLE_ABAP_OBJECTS
from app.grpc_server import start_grpc_server_thread

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Code Fetch Service", version="1.0.0")


def seed_database(db: Session):
    if db.query(ABAPObject).count() == 0:
        for obj in SAMPLE_ABAP_OBJECTS:
            db.add(ABAPObject(**obj))
        db.commit()


@app.on_event("startup")
def startup():
    db = next(get_db())
    seed_database(db)
    start_grpc_server_thread()


class ABAPObjectCreate(BaseModel):
    object_name: str
    object_type: str
    source_code: str


class ABAPObjectResponse(BaseModel):
    id: int
    object_name: str
    object_type: str
    source_code: str
    status: str

    class Config:
        from_attributes = True


@app.get("/health")
def health():
    return {"status": "healthy", "service": "code-fetch-service", "grpc_port": 50051}


@app.get("/objects", response_model=List[ABAPObjectResponse])
def list_objects(db: Session = Depends(get_db)):
    return db.query(ABAPObject).all()


@app.get("/objects/{object_id}", response_model=ABAPObjectResponse)
def get_object(object_id: int, db: Session = Depends(get_db)):
    obj = db.query(ABAPObject).filter(ABAPObject.id == object_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Object not found")
    return obj


@app.post("/objects", response_model=ABAPObjectResponse, status_code=201)
def create_object(payload: ABAPObjectCreate, db: Session = Depends(get_db)):
    existing = db.query(ABAPObject).filter(ABAPObject.object_name == payload.object_name).first()
    if existing:
        raise HTTPException(status_code=409, detail="Object already exists")
    obj = ABAPObject(**payload.dict())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@app.patch("/objects/{object_id}/status")
def update_status(object_id: int, status: str, db: Session = Depends(get_db)):
    obj = db.query(ABAPObject).filter(ABAPObject.id == object_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Object not found")
    obj.status = status
    db.commit()
    return {"id": object_id, "status": status}
