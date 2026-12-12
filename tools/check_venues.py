"""Exercise the live WebGL map picker and count actual draws, including mirrors."""

import argparse
import base64
import json
import statistics
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

venues = (
    "lake",
    "mars",
    "nyc",
    "desert",
    "kyoto",
    "alps",
    "rome",
    "atlantis",
    "eclipse",
)
instrument = """
window.WebSocket = class extends WebSocket {
    constructor(...args) {
        super(...args)
        if (new URL(this.url).pathname !== '/ws') return
        window.socket = this
        this.addEventListener('message', event => {
            const packet = JSON.parse(event.data)
            if (packet.game) window.state = packet
            if (packet.positions) window.rolling = true
        })
    }
}
performance.setResourceTimingBufferSize(1000)
window.samples = []
let triangles = 0, draws = 0
for (const method of ['drawElements','drawElementsInstanced','drawArrays','drawArraysInstanced']) {
    const proto = WebGL2RenderingContext.prototype
    const original = proto[method]
    proto[method] = function(...args) {
        if (args[0] === this.TRIANGLES) {
            const count = method.includes('Elements') ? args[1] : args[2]
            if (window.indexCounts && method.includes("Elements")) indexCounts.add(count)
            triangles += count / 3 * (method.endsWith('Instanced') ? args.at(-1) : 1)
            draws++
        }
        return original.apply(this,args)
    }
}
function sample(t) {
    if (triangles) samples.push([t,triangles,draws])
    triangles = draws = 0
    requestAnimationFrame(sample)
}
requestAnimationFrame(sample)
"""


def read_meshes(path):
    with path.open("rb") as f:
        header = f.read(20)
        return json.loads(f.read(int.from_bytes(header[12:16], "little")))


def lake_proxy_counts():
    doc = read_meshes(Path(__file__).resolve().parents[1] / "assets/lake/props_lod.glb")
    return {
        doc["accessors"][part["indices"]]["count"]
        for part in doc["meshes"][0]["primitives"]
        if doc["materials"][part["material"]]["name"] in ("sled", "flask")
    }


def granite_counts():
    root = Path(__file__).resolve().parents[1] / "assets"
    counts = []
    for name in ("rock_lod.glb", "rock.glb"):
        doc = read_meshes(root / name)
        for part in doc["meshes"][0]["primitives"]:
            if doc["materials"][part["material"]]["name"] == "Granite":
                counts.append(doc["accessors"][part["indices"]]["count"])
    distant, medium, full = counts
    assert distant < medium < full
    return distant, medium, full


def section_counts(venue):
    """Read the two baked index counts so the test follows mesh revisions."""
    if venue in ("lake", "mars"):
        return None
    filename = {"desert": "quarter.glb", "nyc": "broadway.glb"}.get(venue, "valley.glb")
    root = Path(__file__).resolve().parents[1] / "assets" / venue
    sections = {}
    for name in ("house.glb", filename):
        doc = read_meshes(root / name)
        (part,) = doc["meshes"][0]["primitives"]
        sections[f"/{venue}/{name}"] = doc["accessors"][part["indices"]]["count"]
    return sections


def player(browser, compact, errors):
    width = 390 if compact else 1100
    page = browser.new_page(
        viewport={"width": width, "height": 780},
        has_touch=compact,
        device_scale_factor=3 if compact else 1,
    )
    if compact:
        # Use the same CSS pixel fallback as the touch game smoke test.
        page.add_init_script(
            "delete ResizeObserverEntry.prototype.devicePixelContentBoxSize"
        )
    page.on(
        "requestfailed",
        lambda request: errors.append(f"{request.url} failed with {request.failure}"),
    )
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda msg: (
            errors.append(msg.text)
            if msg.type == "error" or "%cERROR" in msg.text
            else None
        ),
    )
    page.add_init_script(instrument)
    return page


def check_rings(page, path):
    """Check the three paint bands on a fresh match before anyone throws."""
    page.wait_for_timeout(700)
    image = page.screenshot(path=path)
    # Sample half a step away from the centre and tee lines. Geometry
    # is in metres, using the match camera and TEE in physics.rs.
    missing = page.evaluate(
        """async data => {
        const frame = new Image()
        frame.src = 'data:image/png;base64,' + data
        await frame.decode()
        const w = frame.width, h = frame.height
        const ctx = new OffscreenCanvas(w,h).getContext('2d')
        ctx.drawImage(frame,0,0)
        const scale = Math.min(w/5.2,h/11.8)
        const y = h/2 - scale*(17.375-16.25)
        const pixels = ctx.getImageData(0,0,w,h).data
        const misses = []
        for (let i=0; i<32; ++i) {
            const a = (i+0.5)*Math.PI/16
            for (const radius of [0.4,0.9,1.55]) {
                const u = Math.floor(w/2+Math.cos(a)*radius*scale)
                const v = Math.floor(y+Math.sin(a)*radius*scale)
                const k = 4*(u+v*w)
                const r=pixels[k], g=pixels[k+1], b=pixels[k+2]
                const ok = radius < 0.6 ? r-g>55 : radius < 1.2 ?
                    Math.min(r,g,b)>145 : b-g>55
                if (!ok) misses.push([u,v,r,g,b])
            }
        }
        return misses
    }""",
        base64.b64encode(image).decode("ascii"),
    )
    if missing:
        raise RuntimeError(f"Obscured rings in {path}: {missing[:6]}")


def match_views(browser, url, venue, output):
    errors = []
    host = player(browser, False, errors)
    guest = player(browser, True, errors)
    for page in (host, guest):
        page.goto(url)
        page.wait_for_function("window.socket?.readyState === 1")
    host.evaluate(
        """map => socket.send(JSON.stringify({
        type:'create',map,practice:false,name:'Granite',rocks:8,ends:10,guard:5,tick:false
    }))""",
        venue,
    )
    host.wait_for_function("window.state?.code")
    guest.evaluate(
        """code => socket.send(JSON.stringify({
        type:'join',code,name:'Pebble'
    }))""",
        host.evaluate("state.code"),
    )
    for page, label in ((host, "host"), (guest, "guest")):
        page.wait_for_function("window.state?.started", timeout=60000)
        assert page.evaluate("state.map") == venue
        check_rings(page, output / f"{venue}-{label}.png")
    host.set_viewport_size({"width": 1920, "height": 600})
    check_rings(host, output / f"{venue}-wide.png")
    host.set_viewport_size({"width": 1100, "height": 780})
    check_rings(host, output / f"{venue}-restored.png")
    shooter = (host, guest)[host.evaluate("state.game.turn")]
    shooter.evaluate("""socket.send(JSON.stringify({
        type:'throw', angle:0, clockwise:true, speed:4.8, revision:state.revision
    }))""")
    for page, label in ((host, "host"), (guest, "guest")):
        page.wait_for_function("window.rolling")
        page.wait_for_timeout(600)
        page.screenshot(path=output / f"{venue}-{label}-chase.png")
    if errors:
        raise RuntimeError(errors)
    host.close()
    guest.close()
    print(json.dumps({"map": venue, "match": "passed"}), flush=True)


def check(browser, url, venue, output, compact, crowded, resize=False, gallery=True):
    errors = []
    page = player(browser, compact, errors)
    width = page.viewport_size["width"]
    sections = section_counts(venue) if resize else None
    proxies = lake_proxy_counts() if resize and venue == "lake" else None
    granite = granite_counts() if resize and crowded else None
    if resize:
        page.add_init_script("""
            window.viewports = new Set()
            window.indexCounts = new Set()
            const gl = WebGL2RenderingContext.prototype
            const viewport = gl.viewport
            gl.viewport = function(x,y,w,h) {
                viewports.add(w+'x'+h)
                return viewport.call(this,x,y,w,h)
            }
        """)
    page.goto(url)
    page.wait_for_function("window.socket?.readyState === 1")
    page.wait_for_timeout(800)

    def tap(x, y):
        if compact:
            page.touchscreen.tap(x, y)
        else:
            page.mouse.click(x, y, delay=170)
        page.wait_for_timeout(300)

    def capture(view):
        page.wait_for_timeout(900)
        page.screenshot(path=output / f"{venue}-{view}.png")
        page.evaluate("samples.length = 0; window.indexCounts?.clear()")
        page.wait_for_timeout(2000)
        data = page.evaluate("samples")
        if errors or len(data) < 2:
            raise RuntimeError(errors or f"No rendered frames for {venue} {view}")
        if granite and view in ("house", "house-restored", "shot"):
            counts = page.evaluate("Array.from(indexCounts)")
            distant, medium, full = granite
            if view == "shot":
                if full not in counts or distant not in counts:
                    raise RuntimeError("Expected a detailed shooter and distant stones")
            elif set(granite).intersection(counts) != {medium if compact else distant}:
                raise RuntimeError(
                    f"Unexpected overhead stone detail in {view}: {counts}"
                )
        if proxies is not None and view in ("house", "shot"):
            visible = proxies.intersection(page.evaluate("Array.from(indexCounts)"))
            if len(proxies) != 2 or visible != (proxies if view == "shot" else set()):
                raise RuntimeError(f"Unexpected Lake detail in {view}: {visible}")
        if sections:
            near, outer = sections.values()
            counts = page.evaluate("Array.from(indexCounts)")
            cropped = view in ("house", "house-restored")
            ice_only = cropped and compact and venue in ("atlantis", "nyc")
            if (near in counts) == ice_only or (outer in counts) == cropped:
                raise RuntimeError(
                    f"Unexpected landscape draws for {venue} {view}: {sections}, got {counts}"
                )
        times, triangles, draws = zip(*data)
        fps = 1000 * (len(times) - 1) / (times[-1] - times[0])
        # Count completed game assets only. Exclude the WASM and page shell.
        assets = page.evaluate("""() => performance.getEntriesByType('resource')
            .filter(r => new URL(r.name).pathname.includes('/assets/'))
            .map(r => [new URL(r.name).pathname, r.encodedBodySize, r.decodedBodySize])""")
        if view == "shot":
            bundles = [a for a in assets if a[0].endswith("/rock_lod.glb")]
            if len(bundles) != 1 or not bundles[0][2]:
                raise RuntimeError(
                    f"Expected one shared stone mesh bundle, got {bundles}"
                )
        if sections and view == "shot":
            for path in sections:
                loads = [a for a in assets if a[0].endswith(path)]
                if len(loads) != 1 or not loads[0][2]:
                    raise RuntimeError(
                        f"Expected one landscape load for {path}, got {loads}"
                    )
        if venue == "lake" and view == "shot":
            for texture in ("needles.png", "branches.png", "props_lod.glb"):
                loads = [a for a in assets if a[0].endswith(f"/lake/{texture}")]
                if len(loads) != 1 or not loads[0][2]:
                    raise RuntimeError(
                        f"Expected one shared {texture} asset, got {loads}"
                    )
        return {
            "map": venue,
            "asset_requests": len(assets),
            "asset_encoded_bytes": sum(a[1] for a in assets),
            "asset_decoded_bytes": sum(a[2] for a in assets),
            "view": view,
            "compact": compact,
            "crowded": crowded,
            "fps": round(fps, 1),
            "mean_triangles": round(statistics.mean(triangles)),
            "triangles": statistics.median(triangles),
            "draws": statistics.median(draws),
        }

    tap(width / 2, 228)
    tap(width / 2, 505)
    if gallery:
        page.screenshot(
            path=output / ("venues-mobile.png" if compact else "venues.png")
        )
    # The center card sits 20 px below the viewport midpoint in both layouts.
    row, column = divmod(venues.index(venue), 3)
    dx, dy = (115, 114) if compact else (287, 189)
    tap(width / 2 + (column - 1) * dx, 410 + (row - 1) * dy)
    tap(width / 2, 560)
    page.wait_for_function("window.state?.started", timeout=60000)
    assert page.evaluate("state.map") == venue
    page.wait_for_timeout(2600)
    if crowded:
        # Leave one red rock available to throw into a full end.
        for i in range(15):
            page.evaluate(
                """i => socket.send(JSON.stringify({
                type:'edit', revision:state.revision,
                edit:{action:'add', team:(1+i)%2, x:(i%5-2)*0.56, z:15.6+Math.floor(i/5)*0.74}
            }))""",
                i,
            )
            page.wait_for_function(
                f"state.game.stones.length === {i + 1}", timeout=5000
            )
    yield capture("house")
    if sections:
        page.set_viewport_size({"width": 1920, "height": 600})
        yield capture("house-wide")
        page.set_viewport_size({"width": width, "height": 780})
        yield capture("house-restored")
    tap(291 if compact else 1040, 738)
    yield capture("shot")
    if resize:
        for name, w, h in [
            ("ultrawide", 1920, 600),
            ("portrait", 390, 780),
            ("restored", width, 780),
        ]:
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(500)
            page.evaluate("viewports.clear()")
            record = capture(name)
            sizes = page.evaluate("Array.from(viewports)")
            # WebGL may also set viewports for UI or shadow passes.
            expected = {
                "ultrawide": "560x144" if compact else "1120x288",
                "portrait": "192x288" if compact else "384x576",
                "restored": "192x288" if compact else "704x464",
            }[name]
            if expected not in sizes:
                raise RuntimeError(f"Missing {expected} reflection in {name}: {sizes}")
            record["viewports"] = sizes
            yield record
    page.evaluate("""socket.send(JSON.stringify({
        type:'throw', angle:0, clockwise:true, speed:4.8, revision:state.revision
    }))""")
    page.wait_for_function("window.rolling")
    yield capture("chase")
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", help="Local server, e.g. 127.0.0.1:8080")
    parser.add_argument("output", type=Path, help="Directory for screenshots")
    parser.add_argument("--maps", choices=venues, nargs="+", default=venues)
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Emulate a 390x780 touch display at 3x density",
    )
    parser.add_argument(
        "--crowded", action="store_true", help="Place 15 stones before the delivery"
    )
    parser.add_argument(
        "--resize",
        action="store_true",
        help="Exercise live ultrawide and portrait changes",
    )
    parser.add_argument(
        "--matches",
        action="store_true",
        help="Check multiplayer scoring rings and both chase views instead of practice",
    )
    args = parser.parse_args()
    if args.matches and (args.compact or args.crowded or args.resize):
        parser.error(
            "--matches already tests full and compact layouts in an empty match"
        )
    args.output.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        flags = (
            ["--use-angle=metal", "--enable-gpu"] if sys.platform == "darwin" else []
        )
        browser = pw.chromium.launch(args=flags)
        for i, venue in enumerate(args.maps):
            if args.matches:
                match_views(browser, "http://" + args.address, venue, args.output)
                continue
            for result in check(
                browser,
                "http://" + args.address,
                venue,
                args.output,
                args.compact,
                args.crowded,
                args.resize,
                gallery=i == 0,
            ):
                print(json.dumps(result), flush=True)
        browser.close()
