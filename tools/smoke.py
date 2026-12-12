import sys
from playwright.sync_api import sync_playwright

instrument = '''
window.WebSocket = class extends WebSocket {
    constructor(...args) {
        super(...args)
        if (new URL(this.url).pathname !== '/ws') return
        window.channel = this
        window.sent = []
        const send = this.send.bind(this)
        this.send = packet => { window.sent.push(JSON.parse(packet).type); send(packet) }
        this.addEventListener('message', event => {
            const data = JSON.parse(event.data)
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
    guest = browser.new_page(viewport={'width':390,'height':780}, has_touch=True)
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
    host.mouse.click(550,539,delay=200)
    check(host,'window.snapshot?.code')
    touch(guest,305,250)
    touch(guest,195,425)
    for character in host.evaluate('snapshot.code'):
        row,column = divmod('23456789ABCDEFGHJKLMNPQRSTUVWXYZ'.index(character),8)
        touch(guest,47+42.25*column,334+48*row)
    touch(guest,307,534)
    for page in pages:
        check(page,'window.snapshot?.started',60000)
    check(guest, 'rink.width === rink.clientWidth * devicePixelRatio')
    shooter = pages[host.evaluate('snapshot.game.turn')]
    shooter.keyboard.press('d')
    shooter.wait_for_timeout(400)
    width = shooter.viewport_size['width']
    shooter.mouse.click(width/2-60,290,delay=200)
    shooter.screenshot(path='/tmp/gamerswithbrooms-house.png')
    shooter.mouse.click(291 if width<500 else 1040,742,delay=200)
    shooter.wait_for_timeout(600)
    shooter.mouse.click(width/2,376,delay=200)
    shooter.wait_for_timeout(350)
    shooter.mouse.move(width/2,456)
    shooter.mouse.down()
    shooter.mouse.move(width/2-12,649)
    shooter.screenshot(path='/tmp/gamerswithbrooms-shot.png')
    shooter.mouse.up()
    check(host,'window.motion?.length > 0')
    shooter.mouse.move(120,370)
    shooter.mouse.down()
    for index in range(3):
        shooter.mouse.move(200-80*(index%2),290+80*(index%2))
    shooter.screenshot(path='/tmp/gamerswithbrooms-chase.png')
    shooter.mouse.up()
    check(shooter,"sent.includes('sweep') && window.swept && window.counterclockwise")
    guest.reload()
    check(guest,'window.snapshot?.started')
    check(guest,'snapshot.game.shot === 1')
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
    solo = browser.new_page(viewport={'width':390,'height':780}, has_touch=True)
    solo.on('pageerror', lambda error: errors.append(error))
    solo.on('console',report)
    solo.add_init_script(instrument)
    solo.goto('http://' + sys.argv[1])
    check(solo,'window.channel?.readyState === 1')
    solo.wait_for_timeout(800)
    touch(solo,195,250)
    touch(solo,195,539)
    check(solo,'window.snapshot?.started && snapshot.game.practice',60000)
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
        touch(solo,260 if team else 145,32)
        check(solo,f'snapshot.game.turn === {team}')
        solo.screenshot(path=f'/tmp/practice-shot-{team}.png')
        solo.mouse.move(195,456)
        solo.mouse.down()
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
