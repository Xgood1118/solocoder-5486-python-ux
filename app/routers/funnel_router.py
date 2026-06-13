from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List
from app.models import FunnelDefine, FunnelDefineResponse, FunnelResult
from app.storage import store
from app.analysis.funnel_analysis import compute_funnel

router = APIRouter(prefix="/api/funnel", tags=["funnel"])


@router.post("/define", response_model=FunnelDefineResponse)
async def define_funnel(fd: FunnelDefine):
    fid = store.define_funnel(fd)
    cfg = store.get_funnel(fid)
    return {
        "funnel_id": fid,
        "name": cfg["name"],
        "steps": [{"event_type": s["event_type"],
                   "page": s.get("page"),
                   "element_id": s.get("element_id"),
                   "name": s.get("name")}
                  for s in cfg["steps"]],
    }


@router.get("/list")
async def list_funnels():
    with store.funnels_lock:
        result = []
        for fid, cfg in store.funnels.items():
            result.append({
                "funnel_id": fid,
                "name": cfg["name"],
                "description": cfg.get("description"),
                "steps_count": len(cfg["steps"]),
                "created_at": cfg.get("created_at"),
            })
        return {"funnels": result}


@router.get("/result")
async def funnel_result(funnel_id: str,
                        start_date: Optional[str] = None,
                        end_date: Optional[str] = None):
    result = compute_funnel(funnel_id, start_date, end_date)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result
