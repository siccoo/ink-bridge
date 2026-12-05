"""Send records to a destination's REST API."""

import httpx


def send(config: dict, payloads: list[dict]) -> list[dict]:
    """config: {url, method?, headers?, batch?: bool, wrap_key?: str}. Returns one result per payload."""
    url = config.get("url")
    if not url:
        raise ValueError("Destination has no webhook URL configured")
    method = config.get("method", "POST").upper()
    headers = {"Content-Type": "application/json", **config.get("headers", {})}
    wrap = config.get("wrap_key")
    with httpx.Client(timeout=30) as client:
        if config.get("batch"):
            body = {wrap: payloads} if wrap else payloads
            r = client.request(method, url, json=body, headers=headers)
            ok = r.is_success
            return [{"ok": ok, "status": r.status_code, "response": r.text[:300]} for _ in payloads]
        results = []
        for p in payloads:
            try:
                r = client.request(method, url, json={wrap: p} if wrap else p, headers=headers)
                results.append({"ok": r.is_success, "status": r.status_code, "response": r.text[:300]})
            except httpx.HTTPError as exc:
                results.append({"ok": False, "error": str(exc)})
        return results
