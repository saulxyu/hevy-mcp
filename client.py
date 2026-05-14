import os
import httpx

BASE_URL = "https://api.hevyapp.com"


def _make_client() -> httpx.Client:
    key = os.environ.get("HEVY_API_KEY")
    if not key:
        raise RuntimeError("HEVY_API_KEY environment variable is not set")
    return httpx.Client(base_url=BASE_URL, headers={"api-key": key}, timeout=30.0)


_client = _make_client()


def get(path: str, **params) -> dict:
    filtered = {k: v for k, v in params.items() if v is not None}
    r = _client.get(path, params=filtered)
    r.raise_for_status()
    return r.json()


def post(path: str, body: dict) -> dict:
    r = _client.post(path, json=body)
    r.raise_for_status()
    return r.json()


def put(path: str, body: dict) -> dict:
    r = _client.put(path, json=body)
    r.raise_for_status()
    return r.json()
