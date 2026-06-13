from fastapi import APIRouter, Query
from typing import Optional
from app.analysis.path_analysis import analyze_path

router = APIRouter(prefix="/api/path", tags=["path"])


@router.get("/analysis")
async def path_analysis(start_page: str,
                        end_page: str,
                        start_date: Optional[str] = None,
                        end_date: Optional[str] = None,
                        min_support_ratio: Optional[float] = None,
                        top_n: Optional[int] = None):
    return analyze_path(
        start_page=start_page,
        end_page=end_page,
        start_date=start_date,
        end_date=end_date,
        min_support_ratio=min_support_ratio,
        top_n=top_n,
    )
