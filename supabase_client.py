from functools import lru_cache

from supabase import Client, create_client

from config import load_config


@lru_cache(maxsize=1)
def get_client() -> Client:
    cfg = load_config()
    return create_client(cfg.supabase_url, cfg.supabase_service_role_key)


if __name__ == "__main__":
    client = get_client()
    cfg = load_config()
    result = client.storage.get_bucket(cfg.bucket_name)
    print(f"Connected. Bucket {cfg.bucket_name!r}: id={result.id} public={result.public}")
