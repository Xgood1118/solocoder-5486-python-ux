import json
import os
import time
import threading
import uuid
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Dict, List, Optional, Any, Tuple
from app.config import settings
from app.models import UXEvent, FunnelDefine


class MemoryStore:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self.events_by_day: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.events_lock = threading.RLock()

        self.funnels: Dict[str, Dict[str, Any]] = {}
        self.funnels_lock = threading.RLock()

        self.user_profiles: Dict[str, Dict[str, Any]] = {}
        self.user_first_seen: Dict[str, int] = {}

        self._dump_thread = None
        self._stop_dump = threading.Event()

        os.makedirs(settings.DATA_DIR, exist_ok=True)
        self._load_from_disk()
        self._start_dump_thread()

    @staticmethod
    def _ts_to_day(ts: int) -> str:
        return datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d")

    @staticmethod
    def _day_to_ts_range(day: str) -> Tuple[int, int]:
        d = datetime.strptime(day, "%Y-%m-%d")
        start = int(d.timestamp() * 1000)
        end = start + 24 * 3600 * 1000 - 1
        return start, end

    def add_events(self, events: List[UXEvent]):
        with self.events_lock:
            for e in events:
                ed = e.model_dump()
                day = self._ts_to_day(ed["timestamp"])
                self.events_by_day[day].append(ed)

                uid = ed["user_id"]
                if uid not in self.user_first_seen:
                    self.user_first_seen[uid] = ed["timestamp"]

                extra = ed.get("extra") or {}
                if uid not in self.user_profiles:
                    self.user_profiles[uid] = {}
                for k in ("user_group", "device", "is_vip", "is_new_user"):
                    if k in extra and k not in self.user_profiles[uid]:
                        self.user_profiles[uid][k] = extra[k]

    def get_events_in_range(self, start_ts: int, end_ts: int) -> List[Dict[str, Any]]:
        start_day = self._ts_to_day(start_ts)
        end_day = self._ts_to_day(end_ts)
        days = []
        d = datetime.strptime(start_day, "%Y-%m-%d")
        end_d = datetime.strptime(end_day, "%Y-%m-%d")
        while d <= end_d:
            days.append(d.strftime("%Y-%m-%d"))
            d += timedelta(days=1)

        result = []
        with self.events_lock:
            for day in days:
                for ev in self.events_by_day.get(day, []):
                    if start_ts <= ev["timestamp"] <= end_ts:
                        result.append(ev)
        return sorted(result, key=lambda x: x["timestamp"])

    def define_funnel(self, funnel_define: FunnelDefine) -> str:
        fid = f"funnel_{uuid.uuid4().hex[:8]}"
        with self.funnels_lock:
            self.funnels[fid] = {
                "funnel_id": fid,
                "name": funnel_define.name,
                "description": funnel_define.description,
                "steps": [s.model_dump() for s in funnel_define.steps],
                "user_group": funnel_define.user_group,
                "device_group": funnel_define.device_group,
                "start_date": funnel_define.start_date,
                "end_date": funnel_define.end_date,
                "created_at": int(time.time() * 1000),
            }
        return fid

    def get_funnel(self, funnel_id: str) -> Optional[Dict[str, Any]]:
        with self.funnels_lock:
            return self.funnels.get(funnel_id)

    def get_user_profile(self, user_id: str) -> Dict[str, Any]:
        return self.user_profiles.get(user_id, {})

    def get_user_first_seen(self, user_id: str) -> Optional[int]:
        return self.user_first_seen.get(user_id)

    def all_user_ids(self) -> List[str]:
        return list(self.user_first_seen.keys())

    def _get_dump_path(self, filename: str) -> str:
        return os.path.join(settings.DATA_DIR, filename)

    def _start_dump_thread(self):
        self._dump_thread = threading.Thread(target=self._dump_loop, daemon=True)
        self._dump_thread.start()

    def _dump_loop(self):
        while not self._stop_dump.is_set():
            self.dump_to_disk()
            self._stop_dump.wait(settings.DUMP_INTERVAL_SECONDS)

    def stop_dump(self):
        self._stop_dump.set()
        if self._dump_thread:
            self._dump_thread.join(timeout=5)

    def dump_to_disk(self):
        try:
            with self.events_lock:
                for day, evs in self.events_by_day.items():
                    safe_day = day.replace("-", "")
                    path = self._get_dump_path(f"events_{safe_day}.json")
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(evs, f, ensure_ascii=False)

                meta = {
                    "user_profiles": self.user_profiles,
                    "user_first_seen": self.user_first_seen,
                    "funnels": self.funnels,
                    "days": list(self.events_by_day.keys()),
                }
                meta_path = self._get_dump_path("meta.json")
                with open(meta_path, "w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False)
        except Exception as e:
            print(f"[dump_to_disk] error: {e}")

    def _load_from_disk(self):
        try:
            meta_path = self._get_dump_path("meta.json")
            if os.path.exists(meta_path):
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                self.user_profiles = meta.get("user_profiles", {})
                self.user_first_seen = meta.get("user_first_seen", {})
                self.funnels = meta.get("funnels", {})

            with self.events_lock:
                self.events_by_day.clear()
                for fname in os.listdir(settings.DATA_DIR):
                    if fname.startswith("events_") and fname.endswith(".json"):
                        day_part = fname[len("events_"): -len(".json")]
                        y, m, d = day_part[:4], day_part[4:6], day_part[6:8]
                        day = f"{y}-{m}-{d}"
                        path = os.path.join(settings.DATA_DIR, fname)
                        with open(path, "r", encoding="utf-8") as f:
                            self.events_by_day[day] = json.load(f)
        except Exception as e:
            print(f"[_load_from_disk] error: {e}")


store = MemoryStore()
