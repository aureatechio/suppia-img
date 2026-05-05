from functools import lru_cache
from io import BytesIO
from typing import Literal

import httpx
from PIL import Image
from rembg import new_session, remove

from config import Config, load_config

Orientation = Literal["H", "V"]
Bbox = tuple[int, int, int, int]

_ALPHA_FOREGROUND_THRESHOLD = 240
_ALPHA_BACKGROUND_THRESHOLD = 10
_ALPHA_ERODE_SIZE = 10
_FOREGROUND_ALPHA_CUTOFF = 16
_MIN_BBOX_SIDE = 8


class SegmentationQualityError(Exception):
    """Raised when background removal produced an unusable mask."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def download_image(url: str, *, timeout: float = 30.0) -> bytes:
    response = httpx.get(url, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        raise ValueError(f"not an image: {content_type!r}")
    return response.content


@lru_cache(maxsize=4)
def _get_session(model_name: str):
    """Cache rembg sessions per model — BiRefNet is ~885MB and must not reload per image."""
    return new_session(model_name)


def remove_background(image_bytes: bytes, cfg: Config) -> Image.Image:
    session = _get_session(cfg.rembg_model)
    if cfg.enable_alpha_matting:
        out_bytes = remove(
            image_bytes,
            session=session,
            alpha_matting=True,
            alpha_matting_foreground_threshold=_ALPHA_FOREGROUND_THRESHOLD,
            alpha_matting_background_threshold=_ALPHA_BACKGROUND_THRESHOLD,
            alpha_matting_erode_size=_ALPHA_ERODE_SIZE,
        )
    else:
        out_bytes = remove(image_bytes, session=session)
    return Image.open(BytesIO(out_bytes)).convert("RGBA")


def validate_segmentation(
    rgba: Image.Image, original_size: tuple[int, int], min_ratio: float
) -> None:
    alpha = rgba.split()[-1]
    bbox = alpha.getbbox()
    if bbox is None:
        raise SegmentationQualityError("empty_after_bg_removal")
    left, top, right, bottom = bbox
    if (right - left) < _MIN_BBOX_SIDE or (bottom - top) < _MIN_BBOX_SIDE:
        raise SegmentationQualityError("degenerate_bbox")
    fg_pixels = sum(1 for px in alpha.getdata() if px > _FOREGROUND_ALPHA_CUTOFF)
    orig_w, orig_h = original_size
    ratio = fg_pixels / max(1, orig_w * orig_h)
    if ratio < min_ratio:
        raise SegmentationQualityError(f"foreground_ratio={ratio:.3f}")


def compute_bbox(img: Image.Image) -> Bbox:
    alpha = img.split()[-1]
    bbox = alpha.getbbox()
    if bbox is None:
        raise SegmentationQualityError("empty_after_bg_removal")
    return bbox


def classify_orientation(bbox: Bbox, tolerance: float) -> Orientation:
    left, top, right, bottom = bbox
    w = right - left
    h = bottom - top
    return "H" if w > h * (1 + tolerance) else "V"


def compose_canvas(img: Image.Image, bbox: Bbox, size: int, padding: int) -> Image.Image:
    cropped = img.crop(bbox)
    cw, ch = cropped.size
    max_side = size - 2 * padding
    scale = min(max_side / cw, max_side / ch)
    new_w = max(1, int(cw * scale))
    new_h = max(1, int(ch * scale))
    resized = cropped.resize((new_w, new_h), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(resized, ((size - new_w) // 2, (size - new_h) // 2), resized)
    return canvas


def serialize_png(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def process_image(url: str, cfg: Config | None = None) -> tuple[bytes, Orientation]:
    cfg = cfg or load_config()
    raw = download_image(url)
    original_size = Image.open(BytesIO(raw)).size
    rgba = remove_background(raw, cfg)
    validate_segmentation(rgba, original_size, cfg.min_foreground_ratio)
    bbox = compute_bbox(rgba)
    orientation = classify_orientation(bbox, cfg.orientation_tolerance)
    canvas = compose_canvas(rgba, bbox, cfg.canvas_size, cfg.canvas_padding)
    return serialize_png(canvas), orientation


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("usage: python pipeline.py <url> [out.png]", file=sys.stderr)
        sys.exit(2)
    url = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else "out.png"
    png_bytes, orient = process_image(url)
    with open(out_path, "wb") as f:
        f.write(png_bytes)
    print(f"saved {out_path} orientation={orient} size={len(png_bytes)} bytes")
