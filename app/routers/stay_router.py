from fastapi import APIRouter, Query
from typing import Optional
from app.analysis.stay_analysis import analyze_stay, detect_stay_anomaly, analyze_stay_hourly, analyze_input

router = APIRouter(prefix="/api/stay", tags=["stay"])


@router.get("/stats")
async def stay_stats(start_date: Optional[str] = None,
                     end_date: Optional[str] = None,
                     page: Optional[str] = None):
    return analyze_stay(start_date, end_date, page)


@router.get("/anomaly")
async def stay_anomaly(current_start: str,
                       current_end: str,
                       baseline_start: str,
                       baseline_end: str):
    return detect_stay_anomaly(current_start, current_end, baseline_start, baseline_end)


@router.get("/hourly")
async def stay_hourly(page: str,
                      start_date: str,
                      end_date: str):
    return analyze_stay_hourly(page, start_date, end_date)


@router.get("/input")
async def input_stats(start_date: Optional[str] = None,
                      end_date: Optional[str] = None):
    return analyze_input(start_date, end_date)
