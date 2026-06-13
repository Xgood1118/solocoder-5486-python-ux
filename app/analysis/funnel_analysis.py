from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
from app.storage import store


def _parse_date_to_ts(date_str: str, end_of_day: bool = False) -> int:
    from datetime import datetime
    d = datetime.strptime(date_str, "%Y-%m-%d")
    if end_of_day:
        d = d.replace(hour=23, minute=59, second=59)
    return int(d.timestamp() * 1000)


def _filter_events(events: List[Dict[str, Any]], funnel_cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    user_group = funnel_cfg.get("user_group")
    device_group = funnel_cfg.get("device_group")
    if not user_group and not device_group:
        return events
    result = []
    for ev in events:
        uid = ev["user_id"]
        prof = store.get_user_profile(uid)
        if user_group:
            ug = prof.get("user_group") or prof.get("is_vip") or prof.get("is_new_user") or "normal"
            if isinstance(ug, bool):
                ug = "vip" if ug else "normal"
            if ug != user_group:
                continue
        if device_group:
            dev = prof.get("device", "")
            if device_group.lower() not in dev.lower():
                continue
        result.append(ev)
    return result


def _match_step(ev: Dict[str, Any], step: Dict[str, Any]) -> bool:
    if ev["event_type"] != step["event_type"]:
        return False
    if step.get("page") and ev.get("page") != step["page"]:
        return False
    if step.get("element_id") and ev.get("element_id") != step["element_id"]:
        return False
    return True


def compute_funnel(funnel_id: str,
                   start_date: Optional[str] = None,
                   end_date: Optional[str] = None) -> Dict[str, Any]:
    funnel_cfg = store.get_funnel(funnel_id)
    if not funnel_cfg:
        return {"error": "funnel not found"}

    cfg_start = funnel_cfg.get("start_date") or start_date
    cfg_end = funnel_cfg.get("end_date") or end_date

    from datetime import datetime, timedelta
    now = datetime.now()
    if not cfg_start:
        cfg_start = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    if not cfg_end:
        cfg_end = now.strftime("%Y-%m-%d")

    start_ts = _parse_date_to_ts(cfg_start, False)
    end_ts = _parse_date_to_ts(cfg_end, True)

    all_events = store.get_events_in_range(start_ts, end_ts)
    all_events = _filter_events(all_events, funnel_cfg)

    steps = funnel_cfg["steps"]
    session_events: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev in all_events:
        session_events[ev["session_id"]].append(ev)

    for sid in session_events:
        session_events[sid].sort(key=lambda x: x["timestamp"])

    step_enter_users: List[set] = [set() for _ in steps]
    step_enter_sessions: List[set] = [set() for _ in steps]
    step_session_first: Dict[int, Dict[str, str]] = defaultdict(dict)

    for sid, evs in session_events.items():
        uid = evs[0]["user_id"]
        step_idx = 0
        session_steps_hit = set()

        for ev in evs:
            if step_idx >= len(steps):
                break
            if step_idx in session_steps_hit:
                continue
            if _match_step(ev, steps[step_idx]):
                session_steps_hit.add(step_idx)
                step_enter_users[step_idx].add(uid)
                step_enter_sessions[step_idx].add(sid)
                if sid not in step_session_first[step_idx]:
                    step_session_first[step_idx][sid] = uid
                step_idx += 1

    steps_result = []
    total_users_first = len(step_enter_users[0]) if step_enter_users else 0

    for i, step in enumerate(steps):
        enter_users = len(step_enter_users[i])
        if i == 0:
            prev_users = enter_users
            conv = 1.0 if enter_users > 0 else 0.0
        else:
            prev_users = len(step_enter_users[i - 1])
            conv = (enter_users / prev_users) if prev_users > 0 else 0.0

        drop_users = prev_users - enter_users

        drop_list = []
        if i > 0:
            drop_list = list(step_enter_users[i - 1] - step_enter_users[i])

        steps_result.append({
            "step_index": i,
            "step_name": step.get("name") or f"Step {i + 1}",
            "event_type": step["event_type"],
            "page": step.get("page"),
            "element_id": step.get("element_id"),
            "enter_users": enter_users,
            "conversion_rate": round(conv, 6),
            "drop_users": drop_users,
            "drop_user_list": drop_list[:200],
        })

    return {
        "funnel_id": funnel_id,
        "name": funnel_cfg["name"],
        "total_users": total_users_first,
        "start_date": cfg_start,
        "end_date": cfg_end,
        "steps": steps_result,
    }
