import re

from supabase import Client

from config import Config, load_config
from pipeline import Orientation
from supabase_client import get_client


def build_filename(product_id: str, sku: str | None, orientation: Orientation) -> str:
    base = sku.strip() if sku and sku.strip() else product_id
    sanitized = re.sub(r"[^A-Za-z0-9_-]", "-", base)
    sanitized = re.sub(r"-+", "-", sanitized).strip("-")
    if not sanitized:
        sanitized = product_id
    return f"{sanitized}_{orientation}.png"


def upload_png(client: Client, bucket: str, filename: str, png_bytes: bytes) -> None:
    client.storage.from_(bucket).upload(
        path=filename,
        file=png_bytes,
        file_options={"content-type": "image/png", "upsert": "true"},
    )


def update_row(
    client: Client, product_id: str, public_url: str, orientation: Orientation
) -> None:
    client.table("catalog_products").update(
        {
            "image_url_tratada": public_url,
            "image_orientation": orientation.lower(),
        }
    ).eq("id", product_id).execute()


def persist(
    product_id: str,
    sku: str | None,
    orientation: Orientation,
    png_bytes: bytes,
    cfg: Config | None = None,
    client: Client | None = None,
) -> str:
    cfg = cfg or load_config()
    client = client or get_client()
    filename = build_filename(product_id, sku, orientation)
    upload_png(client, cfg.bucket_name, filename, png_bytes)
    public_url = (
        f"{cfg.supabase_url}/storage/v1/object/public/{cfg.bucket_name}/{filename}"
    )
    update_row(client, product_id, public_url, orientation)
    return public_url


if __name__ == "__main__":
    import sys

    from pipeline import process_image

    if len(sys.argv) < 3:
        print(
            "usage: python persistence.py <image_url> <product_id> [sku]",
            file=sys.stderr,
        )
        sys.exit(2)

    image_url = sys.argv[1]
    product_id = sys.argv[2]
    sku = sys.argv[3] if len(sys.argv) > 3 else None

    png_bytes, orientation = process_image(image_url)
    public_url = persist(product_id, sku, orientation, png_bytes)
    print(f"uploaded → {public_url}  orientation={orientation}")
