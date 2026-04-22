import argparse
from datetime import datetime

from tqdm import tqdm

from config import load_config
from persistence import persist
from pipeline import process_image
from supabase_client import get_client


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch image processing for catalog_products")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Max rows to process (omit = all pending)",
    )
    return parser.parse_args()


def fetch_pending(client, limit: int | None) -> list[dict]:
    query = (
        client.table("catalog_products")
        .select("id, image_url, sku")
        .filter("image_url", "not.like", "%images.unsplash.com%")
        .or_("image_url_tratada.is.null,image_orientation.is.null")
    )
    if limit is not None:
        query = query.limit(limit)
    return query.execute().data


def main() -> None:
    args = parse_args()
    cfg = load_config()
    client = get_client()

    rows = fetch_pending(client, args.limit)
    print(f"Found {len(rows)} pending rows.")

    success = 0
    for row in tqdm(rows, desc="processing", unit="img"):
        try:
            png_bytes, orientation = process_image(row["image_url"], cfg)
            persist(row["id"], row.get("sku"), orientation, png_bytes, cfg, client)
            success += 1
        except Exception as exc:
            ts = datetime.now().isoformat(timespec="seconds")
            print(f"\n[FAIL] {ts} product_id={row['id']} reason={exc} type={type(exc).__name__}")

    print(f"Done. {success}/{len(rows)} processed successfully.")


if __name__ == "__main__":
    main()
