from typing import List, Dict, Any, Optional
from collections import defaultdict
from datetime import datetime, timedelta
from app.storage import store


RETENTION_DAYS = [1, 3, 7, 14, 30]


def _ts_to_day_str(ts: int) -> str:
    return datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d")


def _day_str_to_ts(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").timestamp() * 1000)


def compute_retention(cohort_date: str,
                      days: Optional[List[int]] = None) -> Dict[str, Any]:
    """
    计算 cohort_date 当天注册/首次访问的新用户 N 日留存
    """
    days = days or RETENTION_DAYS
    cohort_start = _day_str_to_ts(cohort_date)
    cohort_end = cohort_start + 24 * 3600 * 1000 - 1

    all_user_ids = store.all_user_ids()
    cohort_users = []
    for uid in all_user_ids:
        first_seen = store.get_user_first_seen(uid)
        if first_seen and cohort_start <= first_seen <= cohort_end:
            cohort_users.append(uid)

    max_days = max(days) if days else 30
    end_ts = cohort_end + max_days * 24 * 3600 * 1000
    all_events = store.get_events_in_range(cohort_start, end_ts)

    user_active_days: Dict[str, set] = defaultdict(set)
    for ev in all_events:
        uid = ev["user_id"]
        if uid not in set(cohort_users):
            continue
        day_offset = (ev["timestamp"] - cohort_start) // (24 * 3600 * 1000)
        if day_offset >= 0:
            user_active_days[uid].add(int(day_offset))

    total = len(cohort_users)
    retention = []
    for d in sorted(days):
        retained = sum(1 for uid in cohort_users if d in user_active_days[uid])
        rate = retained / total if total > 0 else 0.0
        retention.append({
            "day": d,
            "retained_users": retained,
            "retention_rate": round(rate, 6),
        })

    return {
        "cohort_date": cohort_date,
        "total_users": total,
        "retention": retention,
    }


def retention_range(start_cohort: str, end_cohort: str,
                    days: Optional[List[int]] = None) -> Dict[str, Any]:
    start_d = datetime.strptime(start_cohort, "%Y-%m-%d")
    end_d = datetime.strptime(end_cohort, "%Y-%m-%d")
    cohorts = []
    cur = start_d
    while cur <= end_d:
        cohorts.append(cur.strftime("%Y-%m-%d"))
        cur += timedelta(days=1)

    result = []
    for cd in cohorts:
        r = compute_retention(cd, days)
        result.append(r)
    return {"cohorts": result}
