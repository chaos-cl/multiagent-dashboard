#!/usr/bin/env python3
"""
E2E Test Suite for Multi-Agent Dashboard
Tests: page load, agent cards, tab switching, token chart, API endpoints, console errors
"""
import sys
import time
import json
import urllib.request
from playwright.sync_api import sync_playwright

BASE = "http://localhost:18787"
FAILURES = []

def check(name, condition, detail=""):
    status = "✅" if condition else "❌"
    print(f"  {status} {name}{' — ' + detail if detail else ''}")
    if not condition:
        FAILURES.append(name)

def api_get(path):
    for attempt in range(3):
        try:
            req = urllib.request.Request(f"{BASE}{path}")
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read())
        except Exception:
            if attempt < 2:
                time.sleep(2)
    return 0, {"error": "timeout after 3 attempts"}

def test_api():
    print("\n─── API Tests ───")
    t0 = time.time()

    st, data = api_get("/api/agents")
    check("GET /api/agents returns 200", st == 200, f"status={st}")
    agents = data.get("agents", {})
    check("agents object present", bool(agents))
    check("4 agents configured", len(agents) == 4, f"found {len(agents)}")

    st, data = api_get("/api/ccb/status")
    check("GET /api/ccb/status returns 200", st == 200, f"status={st}")
    ccb_agents = data.get("agents", [])
    check("CCB agents list matches", set(ccb_agents) == {"claude", "codex", "opencode", "gemini"})

    st, data = api_get("/api/events")
    check("GET /api/events returns 200", st == 200, f"status={st}")

    st, data = api_get("/api/tokens")
    check("GET /api/tokens returns 200", st == 200, f"status={st}")
    history = data.get("history", [])
    check("token history has data", len(history) > 0, f"{len(history)} entries")
    totals = data.get("totals", {})
    check("token totals cover all agents", set(totals.keys()) == {"claude", "codex", "opencode", "gemini"},
          f"found: {list(totals.keys())}")

    elapsed = (time.time() - t0) * 1000
    print(f"  API tests completed in {elapsed:.0f}ms")

def test_browser():
    print("\n─── Browser Tests ───")
    console_errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})

        page.on("console", lambda msg: (
            console_errors.append(f"[{msg.type}] {msg.text}") if msg.type == "error" else None
        ))

        t0 = time.time()
        page.goto(BASE, timeout=20000)
        page.wait_for_load_state("domcontentloaded")
        page.wait_for_selector("h1", timeout=10000)
        load_ms = (time.time() - t0) * 1000
        check("page DOM loads within 3s", load_ms < 3000, f"{load_ms:.0f}ms")

        # Wait for React to mount and fetch agent data
        page.wait_for_selector(".agent-card", timeout=15000)
        react_ms = (time.time() - t0) * 1000
        check("React mounts within 15s", react_ms < 15000, f"{react_ms:.0f}ms")
        check("page title is correct", page.title() == "Multi-Agent Dashboard")

        check("heading visible", page.locator("h1").is_visible())

        agent_cards = page.locator(".agent-card")
        card_count = agent_cards.count()
        check("agent cards rendered", card_count >= 4, f"found {card_count} cards")

        check("ACTIVITY FEED tab visible", page.get_by_text("ACTIVITY FEED").is_visible())
        check("TOKEN USAGE tab visible", page.get_by_text("TOKEN USAGE").is_visible())
        check("TOKEN CHART tab visible", page.get_by_text("TOKEN CHART").is_visible())

        page.get_by_text("TOKEN USAGE").click()
        page.wait_for_timeout(2000)
        check("Token Usage panel shows agent bars", page.locator(".token-bar").count() >= 1)

        page.get_by_text("TOKEN CHART").click()
        page.wait_for_timeout(1000)
        canvas = page.locator("canvas")
        check("token chart canvas rendered", canvas.count() >= 1)
        check("no console errors on chart render", len(console_errors) == 0,
              f"errors: {console_errors[:3] if console_errors else 'none'}")

        page.get_by_text("ACTIVITY FEED").click()
        page.wait_for_timeout(500)
        feed_visible = page.locator(".activity-feed").is_visible() or page.locator(".empty-state").is_visible()
        check("activity feed section visible", feed_visible)

        page.screenshot(path="/tmp/e2e_test_final.png", full_page=False)

        browser.close()

    elapsed_ms = load_ms
    print(f"  Browser tests completed in {elapsed_ms:.0f}ms")

if __name__ == "__main__":
    print("=" * 50)
    print("Multi-Agent Dashboard E2E Test Suite")
    print(f"Target: {BASE}")
    print("=" * 50)

    test_api()
    test_browser()

    print("\n" + "=" * 50)
    if FAILURES:
        print(f"❌ {len(FAILURES)} FAILURE(S):")
        for f in FAILURES:
            print(f"   - {f}")
        sys.exit(1)
    else:
        print("✅ ALL TESTS PASSED")
        sys.exit(0)
