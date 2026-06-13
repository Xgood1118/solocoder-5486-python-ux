from typing import List, Dict, Any, Tuple, Optional
from collections import defaultdict, Counter
from app.storage import store
from app.config import settings


def _build_user_page_sequences(events: List[Dict[str, Any]]) -> Dict[str, List[Tuple[str, int]]]:
    user_events: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev in events:
        if ev["event_type"] == "page_view":
            user_events[ev["user_id"]].append(ev)

    user_sequences: Dict[str, List[Tuple[str, int]]] = {}
    for uid, evs in user_events.items():
        evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
        seq = []
        for ev in evs_sorted:
            page = ev.get("page")
            if page and (not seq or seq[-1][0] != page):
                seq.append((page, ev["timestamp"]))
        if seq:
            user_sequences[uid] = seq
    return user_sequences


def _prefixspan(sequences: List[List[str]], min_support: int) -> List[Tuple[List[str], int]]:
    result = []

    def project_db(db: List[List[str]], prefix: List[str]) -> List[List[str]]:
        projected = []
        for seq in db:
            if not prefix:
                projected.append(seq)
                continue
            idx = 0
            for item in prefix:
                found = False
                while idx < len(seq):
                    if seq[idx] == item:
                        found = True
                        idx += 1
                        break
                    idx += 1
                if not found:
                    break
            else:
                projected.append(seq[idx:])
        return projected

    def mine(db: List[List[str]], prefix: List[str]):
        if not db:
            return

        item_count = Counter()
        for seq in db:
            seen = set()
            for item in seq:
                if item not in seen:
                    item_count[item] += 1
                    seen.add(item)

        frequent = [(item, cnt) for item, cnt in item_count.items() if cnt >= min_support]
        frequent.sort(key=lambda x: -x[1])

        for item, cnt in frequent:
            new_prefix = prefix + [item]
            result.append((new_prefix, cnt))
            projected = project_db(db, new_prefix)
            mine(projected, new_prefix)

    mine(sequences, [])
    return result


def analyze_path(start_page: str,
                 end_page: str,
                 start_date: Optional[str] = None,
                 end_date: Optional[str] = None,
                 min_support_ratio: Optional[float] = None,
                 top_n: Optional[int] = None) -> Dict[str, Any]:
    from datetime import datetime, timedelta

    min_support_ratio = min_support_ratio or settings.PATH_MIN_SUPPORT
    top_n = top_n or settings.PATH_TOP_N

    now = datetime.now()
    if not start_date:
        start_date = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    if not end_date:
        end_date = now.strftime("%Y-%m-%d")

    from app.analysis.funnel_analysis import _parse_date_to_ts
    start_ts = _parse_date_to_ts(start_date, False)
    end_ts = _parse_date_to_ts(end_date, True)

    all_events = store.get_events_in_range(start_ts, end_ts)
    user_seqs = _build_user_page_sequences(all_events)

    valid_paths: List[List[str]] = []
    for uid, seq in user_seqs.items():
        pages = [p for p, _ in seq]
        if start_page not in pages or end_page not in pages:
            continue
        si = pages.index(start_page)
        try:
            ei = pages[si:].index(end_page) + si
        except ValueError:
            continue
        if ei <= si:
            continue
        sub = pages[si:ei + 1]
        valid_paths.append(sub)

    total_valid = len(valid_paths)
    if total_valid == 0:
        return {
            "start_page": start_page,
            "end_page": end_page,
            "total_paths": 0,
            "top_paths": [],
            "sankey_nodes": [],
            "sankey_links": [],
        }

    min_support = max(1, int(total_valid * min_support_ratio))
    patterns = _prefixspan(valid_paths, min_support)

    full_paths = [(p, c) for p, c in patterns if len(p) >= 2 and p[0] == start_page and p[-1] == end_page]
    full_paths.sort(key=lambda x: -x[1])
    top_paths = full_paths[:top_n]

    top_paths_data = []
    for path, count in top_paths:
        top_paths_data.append({
            "path": path,
            "count": count,
            "ratio": round(count / total_valid, 4),
        })

    node_set = set()
    link_counter: Counter = Counter()
    for path, count in top_paths:
        for p in path:
            node_set.add(p)
        for i in range(len(path) - 1):
            link_counter[(path[i], path[i + 1])] += count

    sankey_nodes = []
    node_index = {}
    for i, node in enumerate(sorted(node_set)):
        node_index[node] = i
        node_count = sum(1 for p in valid_paths if node in p)
        sankey_nodes.append({"page": node, "count": node_count})

    sankey_links = []
    for (src, tgt), val in link_counter.items():
        sankey_links.append({
            "source": src,
            "target": tgt,
            "value": val,
        })

    return {
        "start_page": start_page,
        "end_page": end_page,
        "total_paths": total_valid,
        "top_paths": top_paths_data,
        "sankey_nodes": sankey_nodes,
        "sankey_links": sankey_links,
    }
