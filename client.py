import os

import httpx
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://api.hevyapp.com"
_client: httpx.Client | None = None


def _get_client() -> httpx.Client:
    global _client
    if _client is None:
        key = os.environ.get("HEVY_API_KEY")
        if not key:
            raise RuntimeError("HEVY_API_KEY environment variable is not set")
        _client = httpx.Client(
            base_url=BASE_URL, headers={"api-key": key}, timeout=30.0
        )
    return _client


def _raise_for_status(r: httpx.Response) -> None:
    if r.is_success:
        return
    try:
        body = r.json()
    except Exception:
        body = r.text
    raise RuntimeError(
        f"Hevy API error {r.status_code} on {r.request.method} {r.request.url.path}: {body}"
    )


def get(path: str, **params) -> dict:
    filtered = {k: v for k, v in params.items() if v is not None}
    r = _get_client().get(path, params=filtered)
    _raise_for_status(r)
    return r.json()


def post(path: str, body: dict) -> dict:
    r = _get_client().post(path, json=body)
    _raise_for_status(r)
    return r.json()


def put(path: str, body: dict) -> dict:
    r = _get_client().put(path, json=body)
    _raise_for_status(r)
    return r.json()


def delete(path: str) -> dict:
    r = _get_client().delete(path)
    _raise_for_status(r)
    return r.json() if r.content else {}
