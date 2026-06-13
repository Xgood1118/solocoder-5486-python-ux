from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
from datetime import datetime
from app.storage import store
from app.config import settings


def _percentile(sorted_values: List[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * pct
    f = int(k)
    c = f + 1 if f + 1 < len(sorted_values) else f
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


def _associate_stay(events: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    把每个 session 的 page_view 和 stay 关联起来。
    约定：stay 的 timestamp 表示离开时刻，duration_ms 在 extra 里，
    或者 stay.timestamp - 前一个 page_view.timestamp
    """
    session_evs: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev in events:
        if ev["event_type"] in ("page_view", "stay"):
            session_evs[ev["session_id"]].append(ev)

    page_stays = defaultdict(list)
    for sid, evs in session_evs.items():
        evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
        pending_pv = None
        for ev in evs_sorted:
            if ev["event_type"] == "page_view":
                pending_pv = ev
            elif ev["event_type"] == "stay" and pending_pv:
                extra = ev.get("extra") or {}
                duration_ms = extra.get("duration_ms")
                if not duration_ms:
                    duration_ms = ev["timestamp"] - pending_pv["timestamp"]
                if pending_pv.get("page"):
                    page_stays[pending_pv["page"]].append({
                        "user_id": ev["user_id"],
                        "session_id": sid,
                        "start_ts": pending_pv["timestamp"],
                        "end_ts": ev["timestamp"],
                        "duration_ms": duration_ms,
                        "page": pending_pv["page"],
                    })
                pending_pv = None
    return page_stays


def analyze_stay(start_date: Optional[str] = None,
                 end_date: Optional[str] = None,
                 page: Optional[str] = None) -> Dict[str, Any]:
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
    page_stays = _associate_stay(all_events)

    if page:
        target = {page: page_stays.get(page, [])} if page in page_stays else {}
    else:
        target = page_stays

    page_stats = []
    for pg, stays in target.items():
        durations = sorted([s["duration_ms"] for s in stays])
        avg = sum(durations) / len(durations) if durations else 0
        p50 = _percentile(durations, 0.50)
        p95 = _percentile(durations, 0.95)
        page_stats.append({
            "page": pg,
            "avg_ms": round(avg, 2),
            "p50_ms": round(p50, 2),
            "p95_ms": round(p95, 2),
            "count": len(stays),
        })

    page_stats.sort(key=lambda x: -x["count"])

    return {
        "start_date": start_date,
        "end_date": end_date,
        "page_stats": page_stats,
    }


def detect_stay_anomaly(current_start: str, current_end: str,
                        baseline_start: str, baseline_end: str) -> Dict[str, Any]:
    curr = analyze_stay(current_start, current_end)
    base = analyze_stay(baseline_start, baseline_end)

    curr_map = {s["page"]: s for s in curr["page_stats"]}
    base_map = {s["page"]: s for s in base["page_stats"]}

    anomalies = []
    for pg, cs in curr_map.items():
        bs = base_map.get(pg)
        if not bs or cs["count"] < 20 or bs["count"] < 20:
            continue
        prev_p95 = bs["p95_ms"]
        cur_p95 = cs["p95_ms"]
        if prev_p95 <= 0:
            continue
        ratio = cur_p95 / prev_p95
        if ratio <= (1 - settings.STAY_ANOMALY_DROP_RATIO):
            anomalies.append({
                "page": pg,
                "current_p95_ms": cur_p95,
                "previous_p95_ms": prev_p95,
                "drop_ratio": round(1 - ratio, 4),
                "is_anomaly": True,
            })
    return {
        "baseline": {"start": baseline_start, "end": baseline_end},
        "current": {"start": current_start, "end": current_end},
        "anomalies": anomalies,
    }


def analyze_stay_hourly(page: str, start_date: str, end_date: str) -> Dict[str, Any]:
    from app.analysis.funnel_analysis import _parse_date_to_ts
    start_ts = _parse_date_to_ts(start_date, False)
    end_ts = _parse_date_to_ts(end_date, True)

    all_events = store.get_events_in_range(start_ts, end_ts)
    page_stays = _associate_stay(all_events)
    stays = page_stays.get(page, [])

    by_hour = defaultdict(list)
    by_weekday = defaultdict(list)
    for s in stays:
        dt = datetime.fromtimestamp(s["start_ts"] / 1000)
        by_hour[dt.hour].append(s["duration_ms"])
        by_weekday[dt.weekday()].append(s["duration_ms"])

    def avg_p(durs):
        durs_s = sorted(durs)
        return {
            "avg_ms": round(sum(durs) / len(durs), 2) if durs else 0,
            "p50_ms": round(_percentile(durs_s, 0.50), 2),
            "p95_ms": round(_percentile(durs_s, 0.95), 2),
            "count": len(durs),
        }

    return {
        "page": page,
        "by_hour": {str(h): avg_p(d) for h, d in sorted(by_hour.items())},
        "by_weekday": {str(w): avg_p(d) for w, d in sorted(by_weekday.items())},
    }


def analyze_input(start_date: Optional[str] = None,
                  end_date: Optional[str] = None) -> Dict[str, Any]:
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

    session_evs: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev in all_events:
        if ev["event_type"] in ("input", "click"):
            session_evs[ev["session_id"]].append(ev)

    form_stats: Dict[Tuple[str, str], Dict[str, Any]] = defaultdict(lambda: {
        "total_attempts": 0,
        "submitted_count": 0,
        "abandoned_count": 0,
        "abandoned_chars": [],
        "abandoned_stay_ms": [],
    })

    submit_element_ids = {"submit", "submit_btn", "confirm", "ok", "提交", "确认"}

    for sid, evs in session_evs.items():
        evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
        input_groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        for ev in evs_sorted:
            if ev["event_type"] == "input" and ev.get("page") and ev.get("element_id"):
                key = (ev["page"], ev["element_id"])
                input_groups[key].append(ev)
            elif ev["event_type"] == "click":
                eid = (ev.get("element_id") or "").lower()
                etxt = (ev.get("element_text") or "").lower()
                is_submit = eid in submit_element_ids or any(s in etxt for s in ("提交", "确认", "submit", "confirm"))
                if is_submit:
                    for k in list(input_groups.keys()):
                        if input_groups[k] and input_groups[k][0].get("page") == ev.get("page"):
                            form_stats[k]["submitted_count"] += 1
                            input_groups[k] = []

        for key, inputs in input_groups.items():
            if not inputs:
                continue
            form_stats[key]["total_attempts"] += 1
            if inputs:
                last = inputs[-1]
                extra = last.get("extra") or {}
                chars = extra.get("char_count") or 0
                if not chars and last.get("element_text"):
                    chars = len(last["element_text"])
                stay_ms = 0
                if len(inputs) >= 2:
                    stay_ms = inputs[-1]["timestamp"] - inputs[0]["timestamp"]
                else:
                    stay_ms = extra.get("stay_ms", 0)
                form_stats[key]["abandoned_count"] += 1
                form_stats[key]["abandoned_chars"].append(chars)
                form_stats[key]["abandoned_stay_ms"].append(stay_ms)

    result = []
    for (pg, eid), s in form_stats.items():
        total = s["total_attempts"]
        if total == 0:
            continue
        abandoned_chars_avg = sum(s["abandoned_chars"]) / len(s["abandoned_chars"]) if s["abandoned_chars"] else 0
        abandoned_stay_avg = sum(s["abandoned_stay_ms"]) / len(s["abandoned_stay_ms"]) if s["abandoned_stay_ms"] else 0
        result.append({
            "page": pg,
            "element_id": eid,
            "total_attempts": total,
            "abandoned_count": s["abandoned_count"],
            "abandoned_avg_chars": round(abandoned_chars_avg, 2),
            "abandoned_avg_stay_ms": round(abandoned_stay_avg, 2),
            "submitted_count": s["submitted_count"],
            "abandon_rate": round(s["abandoned_count"] / total, 4),
        })

    result.sort(key=lambda x: -x["abandon_rate"])
    return {"start_date": start_date, "end_date": end_date, "inputs": result}
