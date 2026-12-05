"""Browser automation transfer with Playwright, for destinations that have no API.

It types each verified record into the destination's web form the way a person would: find the
field by its visible label, fill or pick the value, press the submit button, repeat.

Works with ordinary HTML forms and with Flutter web apps (Dreamflow/FlutterFlow, such as the
Mediflow app). Flutter draws onto a canvas, so we first switch on Flutter's accessibility tree,
which exposes real labelled elements that Playwright can target.

Runs a visible browser with a persistent profile (data/browser-profile), so you log in once by
hand and later runs reuse the session. Install: pip install playwright && playwright install chromium
"""

import logging
import re
from pathlib import Path

from ..config import BASE_DIR

log = logging.getLogger(__name__)
PROFILE_DIR = BASE_DIR / "data" / "browser-profile"


def available() -> bool:
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return True


def _enable_flutter_semantics(page) -> None:
    ph = page.locator("flt-semantics-placeholder")
    if ph.count():
        ph.first.dispatch_event("click")
        page.wait_for_timeout(500)


def _field(page, label: str):
    exact = re.compile(rf"^\s*{re.escape(label)}\s*\*?\s*$", re.I)
    for loc in (page.get_by_label(exact), page.get_by_placeholder(exact), page.get_by_role("textbox", name=exact),
                page.get_by_label(label), page.get_by_role("button", name=label)):
        if loc.count():
            return loc.first
    raise LookupError(f"Field '{label}' not found on the page")


def _fill_one(page, f: dict, value, override: dict) -> None:
    label = override.get("label", f["label"])
    kind = override.get("kind") or ("chips" if f.get("multi") else "dropdown" if f.get("options") else "text")
    if kind == "skip":
        return
    if override.get("selector"):
        target = page.locator(override["selector"]).first
    elif kind == "chips":
        target = None
    else:
        target = _field(page, label)

    if kind == "text":
        target.click()
        target.fill(str(value))
    elif kind == "dropdown" and target.evaluate("e => e.tagName") == "SELECT":
        target.select_option(label=str(value))
    elif kind == "dropdown":
        target.click()
        page.wait_for_timeout(300)
        opt = page.get_by_role("option", name=str(value))
        (opt.first if opt.count() else page.get_by_text(str(value), exact=True).last).click()
    elif kind == "chips":
        for v in value if isinstance(value, list) else [value]:
            chip = page.get_by_role("checkbox", name=str(v))
            (chip.first if chip.count() else page.get_by_text(str(v), exact=True).first).click()
    page.wait_for_timeout(override.get("delay_ms", 150))


def _run_steps(page, steps: list[dict]) -> None:
    for s in steps:
        a = s.get("action")
        if a == "goto":
            page.goto(s["url"])
        elif a == "click":
            loc = page.locator(s["selector"]) if s.get("selector") else page.get_by_text(s["text"], exact=s.get("exact", False))
            loc.first.click()
        elif a == "wait":
            page.wait_for_timeout(s.get("ms", 1000))
        elif a == "wait_for_text":
            page.get_by_text(s["text"]).first.wait_for(timeout=s.get("timeout", 30000))


def run(config: dict, fields: list[dict], payloads: list[dict], *, dry_run: bool = False) -> list[dict]:
    """config: {url, flutter, form_steps[], submit_text, after_submit_steps[], success_text, field_overrides{}, headless}"""
    from playwright.sync_api import sync_playwright

    if not config.get("url"):
        raise ValueError("Destination has no URL configured")
    by_key = {f["key"]: f for f in fields}
    overrides = config.get("field_overrides", {})
    results: list[dict] = []
    Path(PROFILE_DIR).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(PROFILE_DIR), headless=config.get("headless", False),
                                                   viewport={"width": 1280, "height": 900})
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(config["url"])
        page.wait_for_load_state("networkidle")
        if config.get("login_wait_text"):  # first run: give the user time to sign in by hand
            page.get_by_text(config["login_wait_text"]).first.wait_for(timeout=180000)
        for i, payload in enumerate(payloads):
            try:
                if config.get("flutter", True):
                    _enable_flutter_semantics(page)
                _run_steps(page, config.get("form_steps", []))
                if config.get("flutter", True):
                    _enable_flutter_semantics(page)
                for key, value in payload.items():
                    if key in by_key:
                        _fill_one(page, by_key[key], value, overrides.get(key, {}))
                if dry_run:
                    results.append({"ok": True, "dry_run": True})
                    page.wait_for_timeout(config.get("dry_run_pause_ms", 8000))
                    break
                page.get_by_text(config.get("submit_text", "Submit"), exact=True).last.click()
                _run_steps(page, config.get("after_submit_steps", [{"action": "wait", "ms": 1500}]))
                if config.get("success_text"):  # only count it as saved when the app confirms
                    page.get_by_text(config["success_text"]).first.wait_for(timeout=15000)
                results.append({"ok": True})
            except Exception as exc:
                log.exception("browser transfer failed on record %s", i)
                results.append({"ok": False, "error": str(exc)[:300]})
                page.goto(config["url"])
                page.wait_for_load_state("networkidle")
        ctx.close()
    return results
