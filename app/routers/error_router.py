from fastapi import APIRouter, Query
from typing import Optional
from app.analysis.error_analysis import analyze_errors, get_active_alerts

router = APIRouter(prefix="/api/error", tags=["error"])


@router.get("/stats")
async def error_stats(start_date: Optional[str] = None,
                      end_date: Optional[str] = None,
                      group_by: str = Query("error_type", pattern="^(error_type|page|user|api)$")):
    return analyze_errors(start_date, end_date, group_by)


@router.get("/alerts")
async def error_alerts():
    return get_active_alerts()
