import argparse
import json
from datetime import datetime
from pathlib import Path

from tqdm import tqdm

from config import load_config
from persistence import mark_needs_review, persist
from pipeline import SegmentationQualityError, process_image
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
        .or_("image_needs_review.is.null,image_needs_review.is.false")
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

    processed: list[dict[str, str]] = []
    review_count = 0
    fail_count = 0
    for row in tqdm(rows, desc="processing", unit="img"):
        try:
            png_bytes, orientation = process_image(row["image_url"], cfg)
            public_url = persist(row["id"], row.get("sku"), orientation, png_bytes, cfg, client)
            processed.append({"nome": row.get("sku") or row["id"], "url": public_url})
        except SegmentationQualityError as exc:
            ts = datetime.now().isoformat(timespec="seconds")
            mark_needs_review(row["id"], str(exc), client)
            review_count += 1
            print(f"\n[REVIEW] {ts} product_id={row['id']} reason={exc}")
        except Exception as exc:
            ts = datetime.now().isoformat(timespec="seconds")
            fail_count += 1
            print(f"\n[FAIL] {ts} product_id={row['id']} reason={exc} type={type(exc).__name__}")

    if processed:
        out_path = Path(f"processed_urls_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.json")
        out_path.write_text(json.dumps(processed, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote {len(processed)} entries to {out_path}")

    print(
        f"Done. {len(processed)}/{len(rows)} processed successfully, "
        f"{review_count} flagged for review, {fail_count} failed."
    )


if __name__ == "__main__":
    main()
