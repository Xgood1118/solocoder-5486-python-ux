from fastapi import APIRouter, HTTPException
from app.models import EventBatch
from app.storage import store

router = APIRouter(prefix="/api/events", tags=["events"])


@router.post("")
async def ingest_events(batch: EventBatch):
    if not batch.events:
        return {"status": "ok", "count": 0}

    sorted_events = sorted(batch.events, key=lambda e: e.timestamp)
    store.add_events(sorted_events)
    return {"status": "ok", "count": len(sorted_events)}


@router.get("/count")
async def event_count(day: str = None):
    if day:
        events = store.events_by_day.get(day, [])
        return {"day": day, "count": len(events)}
    total = sum(len(v) for v in store.events_by_day.values())
    return {"total": total, "days": len(store.events_by_day)}
