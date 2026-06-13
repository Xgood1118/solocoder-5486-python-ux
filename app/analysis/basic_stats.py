from typing import Dict, Any, Optional
from collections import defaultdict, Counter
from datetime import datetime, timedelta
from app.storage import store


def get_basic_stats(start_date: Optional[str] = None,
                    end_date: Optional[str] = None) -> Dict[str, Any]:
    from app.analysis.funnel_analysis import _parse_date_to_ts

    now = datetime.now()
    if not start_date:
        start_date = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    if not end_date:
        end_date = now.strftime("%Y-%m-%d")

    start_ts = _parse_date_to_ts(start_date, False)
    end_ts = _parse_date_to_ts(end_date, True)
    all_events = store.get_events_in_range(start_ts, end_ts)

    event_counts = Counter(ev["event_type"] for ev in all_events)

    user_event_count: Counter = Counter()
    for ev in all_events:
        user_event_count[ev["user_id"]] += 1
    top_users = user_event_count.most_common(10)
    top_users_data = [
        {"user_id": uid, "event_count": cnt}
        for uid, cnt in top_users
    ]

    session_evs: Dict[str, list] = defaultdict(list)
    for ev in all_events:
        if ev["event_type"] == "page_view":
            session_evs[ev["session_id"]].append(ev)

    page_entry = Counter()
    page_single_view = Counter()
    for sid, evs in session_evs.items():
        evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
        if not evs_sorted:
            continue
        first_pv = evs_sorted[0].get("page")
        if first_pv:
            page_entry[first_pv] += 1
            if len(evs_sorted) == 1:
                page_single_view[first_pv] += 1

    bounce_stats = []
    for page, entry_cnt in page_entry.items():
        bounce_cnt = page_single_view.get(page, 0)
        bounce_rate = bounce_cnt / entry_cnt if entry_cnt > 0 else 0
        bounce_stats.append({
            "page": page,
            "entry_sessions": entry_cnt,
            "bounce_sessions": bounce_cnt,
            "bounce_rate": round(bounce_rate, 4),
        })
    bounce_stats.sort(key=lambda x: -x["bounce_rate"])
    top_bounce = bounce_stats[:10]

    return {
        "start_date": start_date,
        "end_date": end_date,
        "event_counts": dict(event_counts),
        "total_events": len(all_events),
        "unique_users": len(set(ev["user_id"] for ev in all_events)),
        "unique_sessions": len(set(ev["session_id"] for ev in all_events)),
        "top_users_by_events": top_users_data,
        "top_pages_by_bounce": top_bounce,
    }
