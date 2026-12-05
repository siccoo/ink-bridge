"""File storage: Supabase Storage when configured, otherwise the local filesystem."""

import mimetypes
from pathlib import Path

import httpx

from .config import get_settings


class Storage:
    def put(self, path: str, data: bytes) -> str: ...
    def get(self, path: str) -> bytes: ...


class LocalStorage(Storage):
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, path: str) -> Path:
        full = (self.root / path).resolve()
        if not str(full).startswith(str(self.root.resolve())):
            raise ValueError("Invalid storage path")
        return full

    def put(self, path: str, data: bytes) -> str:
        full = self._resolve(path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(data)
        return path

    def get(self, path: str) -> bytes:
        return self._resolve(path).read_bytes()


class SupabaseStorage(Storage):
    def __init__(self, url: str, key: str, bucket: str):
        self.base = f"{url.rstrip('/')}/storage/v1/object"
        self.bucket = bucket
        self.headers = {"Authorization": f"Bearer {key}", "apikey": key}

    def put(self, path: str, data: bytes) -> str:
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        r = httpx.post(
            f"{self.base}/{self.bucket}/{path}",
            content=data,
            headers={**self.headers, "Content-Type": ctype, "x-upsert": "true"},
            timeout=60,
        )
        r.raise_for_status()
        return path

    def get(self, path: str) -> bytes:
        r = httpx.get(f"{self.base}/authenticated/{self.bucket}/{path}", headers=self.headers, timeout=60)
        r.raise_for_status()
        return r.content


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        s = get_settings()
        if s.supabase_url and s.supabase_service_role_key:
            _storage = SupabaseStorage(s.supabase_url, s.supabase_service_role_key, s.supabase_bucket)
        else:
            _storage = LocalStorage(s.local_storage_dir)
    return _storage
