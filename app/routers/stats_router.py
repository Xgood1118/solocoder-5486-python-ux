from fastapi import APIRouter, Query
from typing import Optional
from app.analysis.basic_stats import get_basic_stats

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("/basic")
async def basic_stats(start_date: Optional[str] = None,
                      end_date: Optional[str] = None):
    return get_basic_stats(start_date, end_date)
