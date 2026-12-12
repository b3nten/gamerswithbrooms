"""Exercise a slow map, failed request and retry with a real local room."""

import argparse
import json
import sys
from pathlib import Path

from check_venues import player
from playwright.sync_api import sync_playwright


def check(browser, url, output, compact):
    label = "practice" if compact else "invite"
    errors, held, ready = [], [], []
    page = player(browser, compact, errors)

    def observe(frame):
        if json.loads(frame).get("type") == "ready":
            ready.append(frame)

    page.on("websocket", lambda socket: socket.on("framesent", observe))
    page.route(
        "**/assets/atlantis/valley.glb", lambda route: held.append(route), times=1
    )
    page.goto(url)
    page.wait_for_function("window.socket?.readyState === 1")
    page.evaluate(
        """practice => socket.send(JSON.stringify({
        type:'create',map:'atlantis',practice,name:'Pebble',rocks:8,ends:10,guard:5,tick:false
    }))""",
        compact,
    )
    page.wait_for_function("window.state?.code")
    code = page.evaluate("state.code")
    page.wait_for_timeout(4000)
    assert len(held) == 1 and not ready and not errors, errors
    page.screenshot(path=output / f"{label}-pending.png")

    held[0].fulfill(status=503, body="Simulated outage")
    page.wait_for_timeout(1400)
    assert not ready and any("503" in str(error) for error in errors), errors
    assert all("503" in str(error) or "valley.glb" in str(error) for error in errors), (
        errors
    )
    errors.clear()
    page.screenshot(path=output / f"{label}-failed.png")

    with page.expect_navigation(timeout=10000):
        if compact:
            page.touchscreen.tap(195, 468)
        else:
            page.mouse.click(550, 468, delay=180)
    page.wait_for_function("window.state?.code")
    assert page.evaluate("state.code") == code
    if compact:
        page.wait_for_function("state.started", timeout=60000)
    else:
        page.wait_for_function(
            "performance.getEntriesByType('resource').some(e => e.name.endsWith('valley.glb') && e.decodedBodySize > 0)"
        )
    page.wait_for_timeout(1500)
    assert len(ready) == 1 and not errors, (ready, errors)
    page.screenshot(path=output / f"{label}-restored.png")
    page.close()
    print(f"{label} resumed the same room after retry", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        flags = (
            ["--use-angle=metal", "--enable-gpu"] if sys.platform == "darwin" else []
        )
        browser = pw.chromium.launch(args=flags)
        for touch in (True, False):
            check(browser, "http://" + args.address, args.output, touch)
        browser.close()
