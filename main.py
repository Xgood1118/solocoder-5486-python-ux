from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import signal
import sys

from app.config import settings
from app.routers import event_router, funnel_router, path_router
from app.routers import stay_router, error_router, retention_router, stats_router
from app.storage import store

app = FastAPI(title="UX Analysis Backend", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(event_router.router)
app.include_router(funnel_router.router)
app.include_router(path_router.router)
app.include_router(stay_router.router)
app.include_router(error_router.router)
app.include_router(retention_router.router)
app.include_router(stats_router.router)


@app.get("/")
async def root():
    return {
        "name": "UX Analysis Backend",
        "version": "1.0.0",
        "endpoints": [
            "POST /api/events",
            "POST /api/funnel/define",
            "GET  /api/funnel/result",
            "GET  /api/path/analysis",
            "GET  /api/stay/stats",
            "GET  /api/stay/input",
            "GET  /api/error/stats",
            "GET  /api/error/alerts",
            "GET  /api/retention/cohort",
            "GET  /api/stats/basic",
        ],
    }


@app.get("/health")
async def health():
    return {"status": "ok",
            "events_total": sum(len(v) for v in store.events_by_day.values()),
            "days": len(store.events_by_day),
            "users": len(store.user_first_seen),
            "funnels": len(store.funnels)}


@app.on_event("shutdown")
def shutdown_event():
    store.stop_dump()
    store.dump_to_disk()
    print("[shutdown] data dumped to disk")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.PORT, reload=False)
