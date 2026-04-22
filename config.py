from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
import os


_ENV_FILE = Path(__file__).parent / ".env.local"
load_dotenv(_ENV_FILE)


def _required(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise RuntimeError(f"Missing required env var: {key}")
    return value


def _int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as e:
        raise RuntimeError(f"Env var {key} must be int, got {raw!r}") from e


def _float(key: str, default: float) -> float:
    raw = os.getenv(key)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as e:
        raise RuntimeError(f"Env var {key} must be float, got {raw!r}") from e


@dataclass(frozen=True)
class Config:
    supabase_url: str
    supabase_service_role_key: str
    bucket_name: str
    canvas_size: int
    canvas_padding: int
    orientation_tolerance: float

    def __post_init__(self) -> None:
        if self.canvas_size <= 0:
            raise RuntimeError(f"CANVAS_SIZE must be > 0, got {self.canvas_size}")
        if self.canvas_padding < 0 or self.canvas_padding * 2 >= self.canvas_size:
            raise RuntimeError(
                f"CANVAS_PADDING must be in [0, CANVAS_SIZE/2), "
                f"got padding={self.canvas_padding} size={self.canvas_size}"
            )
        if self.orientation_tolerance < 0:
            raise RuntimeError(
                f"ORIENTATION_TOLERANCE must be >= 0, got {self.orientation_tolerance}"
            )


def load_config() -> Config:
    return Config(
        supabase_url=_required("SUPABASE_URL"),
        supabase_service_role_key=_required("SUPABASE_SERVICE_ROLE_KEY"),
        bucket_name=_required("BUCKET_NAME"),
        canvas_size=_int("CANVAS_SIZE", 800),
        canvas_padding=_int("CANVAS_PADDING", 80),
        orientation_tolerance=_float("ORIENTATION_TOLERANCE", 0.05),
    )


if __name__ == "__main__":
    cfg = load_config()
    print(f"SUPABASE_URL={cfg.supabase_url}")
    print(f"BUCKET_NAME={cfg.bucket_name}")
    print(f"CANVAS_SIZE={cfg.canvas_size}")
    print(f"CANVAS_PADDING={cfg.canvas_padding}")
    print(f"ORIENTATION_TOLERANCE={cfg.orientation_tolerance}")
    print(f"SUPABASE_SERVICE_ROLE_KEY=<loaded, {len(cfg.supabase_service_role_key)} chars>")
