from typing import List, Dict, Any, Optional
from collections import defaultdict, Counter
from datetime import datetime
from app.storage import store
from app.config import settings


ERROR_TYPE_MAP = {
    "js_error": "JS异常",
    "js": "JS异常",
    "api_5xx": "API 5xx",
    "5xx": "API 5xx",
    "timeout": "接口超时",
    "api_timeout": "接口超时",
    "resource_404": "资源404",
    "404": "资源404",
}


def _classify_error(ev: Dict[str, Any]) -> str:
    extra = ev.get("extra") or {}
    raw = (extra.get("error_type") or ev.get("event_type") or "").lower()
    if raw in ERROR_TYPE_MAP:
        return ERROR_TYPE_MAP[raw]
    msg = (extra.get("message") or "").lower()
    if "script" in raw or "javascript" in raw or raw == "error":
        return "JS异常"
    if "500" in msg or "502" in msg or "503" in msg or "5xx" in raw:
        return "API 5xx"
    if "timeout" in msg or "超时" in msg:
        return "接口超时"
    if "404" in msg:
        return "资源404"
    return raw or "JS异常"


def analyze_errors(start_date: Optional[str] = None,
                   end_date: Optional[str] = None,
                   group_by: str = "error_type") -> Dict[str, Any]:
    from app.analysis.funnel_analysis import _parse_date_to_ts
    from datetime import datetime, timedelta

    now = datetime.now()
    if not start_date:
        start_date = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    if not end_date:
        end_date = now.strftime("%Y-%m-%d")

    start_ts = _parse_date_to_ts(start_date, False)
    end_ts = _parse_date_to_ts(end_date, True)
    all_events = store.get_events_in_range(start_ts, end_ts)

    error_events = [ev for ev in all_events if ev["event_type"] == "error"]

    counter: Counter = Counter()
    user_counter: Dict[str, set] = defaultdict(set)
    by_type = defaultdict(list)

    for ev in error_events:
        etype = _classify_error(ev)
        page = ev.get("page")
        api = (ev.get("extra") or {}).get("api_url") or (ev.get("extra") or {}).get("url")

        if group_by == "error_type":
            key = etype
        elif group_by == "page":
            key = page or "__unknown__"
        elif group_by == "user":
            key = ev["user_id"]
        elif group_by == "api":
            key = api or "__unknown__"
        else:
            key = etype

        counter[key] += 1
        user_counter[key].add(ev["user_id"])
        by_type[etype].append(ev)

    stats = []
    for key, cnt in counter.most_common():
        stats.append({
            "key": key,
            "count": cnt,
            "affected_users": len(user_counter[key]),
        })

    return {
        "start_date": start_date,
        "end_date": end_date,
        "total_errors": len(error_events),
        "group_by": group_by,
        "stats": stats,
    }


def get_active_alerts() -> Dict[str, Any]:
    """
    5分钟窗口内同一错误出现>=10次即告警。
    error_key = error_type + page (可选)
    """
    now_ts = int(datetime.now().timestamp() * 1000)
    window_start = now_ts - settings.ERROR_ALERT_WINDOW_SECONDS * 1000

    recent_events = store.get_events_in_range(window_start, now_ts)
    errors = [ev for ev in recent_events if ev["event_type"] == "error"]

    buckets: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        "count": 0,
        "first_seen": now_ts,
        "last_seen": 0,
        "page": None,
        "error_type": None,
    })

    for ev in errors:
        etype = _classify_error(ev)
        page = ev.get("page")
        key = f"{etype}|{page or '__all__'}"
        b = buckets[key]
        b["count"] += 1
        b["first_seen"] = min(b["first_seen"], ev["timestamp"])
        b["last_seen"] = max(b["last_seen"], ev["timestamp"])
        b["page"] = page
        b["error_type"] = etype

    alerts = []
    for key, b in buckets.items():
        if b["count"] >= settings.ERROR_ALERT_THRESHOLD:
            alerts.append({
                "error_type": b["error_type"],
                "error_key": key,
                "page": b["page"],
                "count": b["count"],
                "first_seen": b["first_seen"],
                "last_seen": b["last_seen"],
            })

    alerts.sort(key=lambda x: -x["count"])
    return {"window_seconds": settings.ERROR_ALERT_WINDOW_SECONDS,
            "threshold": settings.ERROR_ALERT_THRESHOLD,
            "alerts": alerts}
