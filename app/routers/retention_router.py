from fastapi import APIRouter, Query
from typing import Optional, List
from app.analysis.retention_analysis import compute_retention, retention_range

router = APIRouter(prefix="/api/retention", tags=["retention"])


@router.get("/cohort")
async def retention_cohort(cohort_date: str,
                           days: Optional[str] = None):
    day_list = None
    if days:
        try:
            day_list = [int(d) for d in days.split(",") if d.strip()]
        except ValueError:
            day_list = None
    return compute_retention(cohort_date, day_list)


@router.get("/range")
async def retention_range_api(start_cohort: str,
                              end_cohort: str,
                              days: Optional[str] = None):
    day_list = None
    if days:
        try:
            day_list = [int(d) for d in days.split(",") if d.strip()]
        except ValueError:
            day_list = None
    return retention_range(start_cohort, end_cohort, day_list)
