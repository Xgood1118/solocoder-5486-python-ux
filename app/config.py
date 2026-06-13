import os
from pydantic import BaseModel
from typing import Optional


class Settings:
    PORT: int = int(os.getenv("PORT", 8000))
    DATA_DIR: str = os.getenv("DATA_DIR", "./data")
    DUMP_INTERVAL_SECONDS: int = int(os.getenv("DUMP_INTERVAL", 300))

    ERROR_ALERT_WINDOW_SECONDS: int = int(os.getenv("ERROR_ALERT_WINDOW", 300))
    ERROR_ALERT_THRESHOLD: int = int(os.getenv("ERROR_ALERT_THRESHOLD", 10))

    PATH_MIN_SUPPORT: float = float(os.getenv("PATH_MIN_SUPPORT", 0.05))
    PATH_TOP_N: int = int(os.getenv("PATH_TOP_N", 5))

    STAY_ANOMALY_DROP_RATIO: float = float(os.getenv("STAY_ANOMALY_DROP_RATIO", 0.5))


settings = Settings()
