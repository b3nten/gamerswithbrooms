import sys

from check_venues import check_rings
from playwright.sync_api import sync_playwright

instrument = '''
window.WebSocket = class extends WebSocket {
    constructor(...args) {
        super(...args)
        if (new URL(this.url).pathname !== '/ws') return
        window.channel = this
        window.sent = []
        const send = this.send.bind(this)
        this.send = packet => {
            const input = JSON.parse(packet)
            window.sent.push(input.type)
            if (input.type === 'throw') window.releaseSpeed = input.speed
            send(packet)
        }
        this.addEventListener('message', event => {
            const data = JSON.parse(event.data)
            if (data.brush) {
                window.seenBrush = data.brush
                window.brushSamples = (window.brushSamples || 0) + 1
            }
            if (data.game) window.snapshot = data
            if (data.positions) {
                window.motion = data.positions
                if (data.telemetry.spin_rate < 0) window.counterclockwise = true
                if (data.telemetry.drag_reduction > 0 && data.telemetry.sweep_curl > 0) window.swept = true
            }
        })
    }
}
'''


def check(page, condition, timeout=30000):
    page.wait_for_function(condition, timeout=timeout)


def touch(page, left, top):
    page.touchscreen.tap(left, top)
    page.wait_for_timeout(350)


def report(message):
    if message.type == 'error' or '%cERROR' in message.text:
        print(message.text[:800], flush=True)
        errors.append(message.text)


with sync_playwright() as playwright:
    driver = ['--use-angle=metal', '--enable-gpu'] if sys.platform == 'darwin' else ['--enable-unsafe-swiftshader']
    browser = playwright.chromium.launch(args=driver)
    host = browser.new_page(viewport={'width':1100,'height':780})
    guest = browser.new_page(viewport={'width':390,'height':780}, has_touch=True, device_scale_factor=3)
    # Chromium emulation reports the host scale for the device pixel box.
    # Exercise winit's CSS size × pixel ratio fallback for touch pages.
    fallback = 'delete ResizeObserverEntry.prototype.devicePixelContentBoxSize'
    guest.add_init_script(fallback)
    pages = [host, guest]
    errors = []
    for page in pages:
        page.on('pageerror', lambda error: (errors.append(error),print(error,flush=True)))
        page.on('console',report)
        page.add_init_script(instrument)
        page.goto('http://' + sys.argv[1])
        check(page,'window.channel?.readyState === 1')
    host.wait_for_timeout(800)
    host.screenshot(path='/tmp/gamerswithbrooms-lobby.png')
    # Exercise the bottom row so we cannot pass on the default map.
    venue = 'atlantis' if '--atlantis' in sys.argv[2:] else 'eclipse'
    host.mouse.click(680,366,delay=200)
    host.wait_for_timeout(350)
    host.mouse.click(550 if venue == 'atlantis' else 837,599,delay=200)
    host.wait_for_timeout(350)
    host.mouse.click(550,560,delay=200)
    check(host,'window.snapshot?.code')
    touch(guest,305,228)
    touch(guest,195,402)
    for character in host.evaluate('snapshot.code'):
        row,column = divmod('23456789ABCDEFGHJKLMNPQRSTUVWXYZ'.index(character),8)
        touch(guest,47+42.25*column,334+48*row)
    touch(guest,307,534)
    for page in pages:
        check(page,'window.snapshot?.started',60000)
        assert page.evaluate('snapshot.map') == venue
    check(guest, 'rink.width === rink.clientWidth * devicePixelRatio')
    if venue == 'atlantis':
        for role, page in zip(('host', 'guest'), pages):
            check_rings(page, f'/tmp/atlantis-{role}-ring.png')
        # Ultrawide restores the full mesh, including the gallery roof.
        host.set_viewport_size({'width':1920, 'height':600})
        check_rings(host, '/tmp/atlantis-wide-ring.png')
        host.set_viewport_size({'width':1100, 'height':780})
        host.wait_for_timeout(600)
    shooter = pages[host.evaluate('snapshot.game.turn')]
    spectator = guest if shooter == host else host
    shooter.keyboard.press('d')
    shooter.wait_for_timeout(400)
    width = shooter.viewport_size['width']
    shooter.mouse.click(width/2-60,290,delay=200)
    for page in pages:
        check(page, 'snapshot.aim?.[0] < 0')
    assert spectator.evaluate('snapshot.aim') == shooter.evaluate('snapshot.aim')
    spectator.wait_for_timeout(200)
    spectator.screenshot(path='/tmp/gamerswithbrooms-spectating.png')
    shooter.screenshot(path='/tmp/gamerswithbrooms-house.png')
    shooter.mouse.click(291 if width<500 else 1040,742,delay=200)
    shooter.wait_for_timeout(600)
    shooter.screenshot(path='/tmp/gamerswithbrooms-cw.png')
    shooter.mouse.click(width/2,376,delay=200)
    shooter.wait_for_timeout(350)
    shooter.screenshot(path='/tmp/gamerswithbrooms-ccw.png')
    shooter.mouse.move(width/2,456)
    shooter.mouse.down()
    shooter.mouse.move(width/2-12,649)
    shooter.wait_for_timeout(450)
    shooter.screenshot(path='/tmp/gamerswithbrooms-shot.png')
    shooter.mouse.up()
    check(host,'window.motion?.length > 0')
    # A 193 px pull on a 780 px screen is 79.8% power.
    assert abs(shooter.evaluate('window.releaseSpeed') - 4.898) < 0.005
    spectator.bring_to_front()
    shooter.mouse.move(120,370)
    shooter.mouse.down()
    for index in range(9):
        shooter.wait_for_timeout(85)
        shooter.mouse.move(200-80*(index%2),290+80*(index%2))
    check(spectator, 'Math.abs(window.seenBrush?.[2] + 3*Math.PI/4) < 0.00001')
    # Horizontal strokes keep the left handle until the other diagonal is used.
    samples = spectator.evaluate('brushSamples')
    for x in [120, 200, 120, 200]:
        shooter.mouse.move(x,290)
        shooter.wait_for_timeout(85)
    check(spectator, f'brushSamples > {samples} + 4')
    assert abs(spectator.evaluate('seenBrush[2]') + 2.356194) < 0.00001
    for index in range(5):
        shooter.mouse.move(120+80*(index%2),210+80*(index%2))
        shooter.wait_for_timeout(85)
    check(spectator, 'Math.abs(seenBrush[2] + Math.PI/4) < 0.00001')
    spectator.wait_for_timeout(80)
    spectator.screenshot(path='/tmp/gamerswithbrooms-sweep.png')
    shooter.screenshot(path='/tmp/gamerswithbrooms-chase.png')
    shooter.mouse.up()
    check(shooter,"sent.includes('sweep') && window.swept && window.counterclockwise")
    guest.reload()
    check(guest,'window.snapshot?.started')
    check(guest,'snapshot.game.shot === 1')
    assert guest.evaluate('snapshot.map') == venue
    guest.wait_for_timeout(1300)
    guest.screenshot(path='/tmp/gamerswithbrooms-next.png')
    host.mouse.click(1060,39,delay=200)
    host.wait_for_timeout(350)
    host.mouse.click(638,392,delay=200)
    host.wait_for_timeout(350)
    host.screenshot(path='/tmp/gamerswithbrooms-physics.png')
    host.mouse.click(718,341,delay=200)
    host.wait_for_timeout(350)
    host.mouse.click(640,538,delay=200)
    check(guest, 'Math.abs(snapshot.game.tuning.curl - 0.1) < 0.0001')
    touch(guest,359,31)
    touch(guest,195,450)
    touch(guest,195,396)
    check(host,'snapshot.game.winner === 0')
    assert not errors, errors
    print('Invite, ready, motion, reconnect, next turn and forfeit passed')
    host.close()
    guest.close()
    solo = browser.new_page(viewport={'width':390,'height':780}, has_touch=True, device_scale_factor=3)
    solo.on('pageerror', lambda error: errors.append(error))
    solo.on('console',report)
    solo.add_init_script(fallback)
    solo.add_init_script(instrument)
    solo.goto('http://' + sys.argv[1])
    check(solo,'window.channel?.readyState === 1')
    solo.wait_for_timeout(800)
    touch(solo,195,228)
    touch(solo,220,505)  # Open map gallery
    touch(solo,195,296)  # Mars, top center
    touch(solo,195,560)
    check(solo,'window.snapshot?.started && snapshot.game.practice && snapshot.map === "mars"',60000)
    solo.wait_for_timeout(600)
    touch(solo,130,32)
    touch(solo,140,245)
    check(solo,'snapshot.game.stones.length === 1 && snapshot.game.stones[0].team === 0')
    touch(solo,207,32)
    touch(solo,250,245)
    check(solo,'snapshot.game.stones.length === 2 && snapshot.game.stones[1].team === 1')
    solo.mouse.move(140,245)
    solo.mouse.down()
    solo.mouse.move(195,415,steps=8)
    solo.mouse.up()
    check(solo,'Math.abs(snapshot.game.stones[0].x) < 0.02 && snapshot.game.stones[0].z < 15')
    solo.screenshot(path='/tmp/practice-house.png')
    touch(solo,287,32)
    touch(solo,250,245)
    check(solo,'snapshot.game.stones.length === 1 && snapshot.game.stones[0].team === 0')
    for revision, team in enumerate([1,0]):
        touch(solo,291,742)
        touch(solo,140 if team else 85,738)  # Color controls beside House and Shot
        check(solo,f'snapshot.game.turn === {team}')
        solo.screenshot(path=f'/tmp/practice-shot-{team}.png')
        solo.mouse.move(195,456)
        solo.mouse.down()
        solo.mouse.move(195,510)
        if revision == 0:
            solo.wait_for_timeout(400)
            solo.screenshot(path='/tmp/practice-zoom.png')
            solo.mouse.move(195,456)
            solo.wait_for_timeout(300)
            solo.screenshot(path='/tmp/practice-zoom-reset.png')
            solo.mouse.move(195,510)
        solo.mouse.up()
        check(solo,f'snapshot.game.moving && snapshot.game.stones[1].team === {team}')
        check(solo,f'snapshot.revision === {revision+1} && !snapshot.game.moving')
        solo.wait_for_timeout(500)
    touch(solo,359,31)
    touch(solo,195,334)
    check(solo,'snapshot.game.stones.length === 0')
    assert not errors, errors
    print('Solo setup, dragging, removal, both shot colors and clearing passed')
    browser.close()
