# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Purpose

Batch image-processing pipeline for the `catalog_products` table in Supabase. For each pending row it: downloads the original `image_url`, removes the background via `rembg` (U²-Net), crops to the product bbox, classifies orientation (`H`/`V`), centers it on a transparent square canvas, uploads the PNG to Supabase Storage, and writes `image_url_tratada` + `image_orientation` back to the row.

## Commands

Environment uses a local venv and a `.env.local` file (see `.env.example` for required keys: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `BUCKET_NAME`, and pipeline tuning `CANVAS_SIZE` / `CANVAS_PADDING` / `ORIENTATION_TOLERANCE`).

```bash
source .venv/bin/activate
pip install -r requirements.txt

# Batch run (reads pending rows from catalog_products)
python run.py                # all pending
python run.py --limit 10     # first N pending

# Smoke tests for individual modules (each has an __main__ block)
python config.py                                   # print loaded config
python supabase_client.py                          # verify bucket connectivity
python pipeline.py <image_url> [out.png]           # end-to-end image transform to a local file
python persistence.py <image_url> <product_id> [sku]  # process + upload + update row
```

There is **no test suite, linter, or build step**. Validation is manual via `REVIEW_CHECKLIST.md` (visual QA of the first batch in Supabase Studio).

## Architecture

Four modules, each single-responsibility, composed top-down by `run.py`:

- **`config.py`** — loads `.env.local` once at import, exposes a frozen `Config` dataclass with `__post_init__` validation (canvas/padding invariants, non-negative tolerance). Always go through `load_config()`; don't read env vars elsewhere.
- **`supabase_client.py`** — `@lru_cache` singleton `get_client()` using the **service-role key** (bypasses RLS; this is a backend job).
- **`pipeline.py`** — pure image transform, no I/O to Supabase. `process_image(url, cfg) -> (png_bytes, orientation)` chains `download_image` → `remove_background` (rembg/U²-Net, downloads ~90MB model to `~/.u2net/` on first run) → `compute_bbox` (uses alpha channel) → `classify_orientation` (width vs height with `ORIENTATION_TOLERANCE`, bias toward `V` on near-squares) → `compose_canvas` (LANCZOS resize into `CANVAS_SIZE - 2*CANVAS_PADDING`, centered on transparent RGBA) → `serialize_png`.
- **`persistence.py`** — `persist(product_id, sku, orientation, png_bytes, ...)`. Filename is sanitized `{sku or product_id}_{H|V}.png`; uploads with `upsert=true` so reprocessing overwrites; updates `image_url_tratada` (public URL built from `SUPABASE_URL` + bucket + filename) and `image_orientation` (lowercased).

### Pending-row query (in `run.py:fetch_pending`)

Selects from `catalog_products` where `image_url` is **not** an `images.unsplash.com` placeholder **and** either `image_url_tratada` or `image_orientation` is null. This is the definition of "pending" — re-running is idempotent because processed rows drop out of the filter.

### Error handling

`run.py` catches per-row exceptions and prints `[FAIL] ts=... product_id=... reason=... type=...`; the loop continues. There is no retry, no dead-letter, no structured logging — failures are surfaced in stdout only. Keep exceptions informative (type + message).

## Conventions

- Type hints everywhere; `Literal["H", "V"]` for orientation at the pipeline boundary, lowercased only when writing to the DB column.
- Frozen dataclass + explicit validation over ad-hoc dicts for config.
- Each module ships a minimal `__main__` smoke-test block — keep them working when you change signatures.
- Portuguese is used in planning/spec docs (`prd.md`, `backlog.md`, `map.md`, `REVIEW_CHECKLIST.md`); code and identifiers stay in English.
