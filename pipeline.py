from io import BytesIO
from typing import Literal

import httpx
from PIL import Image
from rembg import remove

from config import Config, load_config

Orientation = Literal["H", "V"]
Bbox = tuple[int, int, int, int]


def download_image(url: str, *, timeout: float = 30.0) -> bytes:
    response = httpx.get(url, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        raise ValueError(f"not an image: {content_type!r}")
    return response.content


def remove_background(image_bytes: bytes) -> Image.Image:
    """Remove fundo via rembg (U²-Net). Primeira execução baixa ~90MB pra ~/.u2net/."""
    out_bytes = remove(image_bytes)
    return Image.open(BytesIO(out_bytes)).convert("RGBA")


def compute_bbox(img: Image.Image) -> Bbox:
    alpha = img.split()[-1]
    bbox = alpha.getbbox()
    if bbox is None:
        raise ValueError("empty image after bg removal")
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
    rgba = remove_background(raw)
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
