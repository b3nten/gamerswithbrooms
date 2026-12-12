# gamerswithbrooms

gamerswithbrooms is a browser curling game with solo practice and two-player matches. Bevy handles the scene, UI, camera, gestures and rendering. Trunk generates the browser loader. The client uses browser WebSockets and tab-scoped storage through Rust. The game server has no rendering or Bevy dependency.

## Run

Use a current stable Rust toolchain with `wasm32-unknown-unknown` and Trunk. Run from the workspace root:

```sh
rustup target add wasm32-unknown-unknown
trunk build --release
cargo run --release -p server
```

Open `127.0.0.1:8080` and choose **Practice** to play alone. For a match, create a room and enter its code in a second tab or browser. For a phone on a trusted LAN, set `BIND=0.0.0.0:8080` and use the computer's LAN address. For development, run `trunk serve --release` alongside the game server; port 8081 proxies `/ws` to 8080.

For deployment, serve `dist/` and forward `/ws` to the same running game server via HTTPS with WebSocket upgrades enabled. The Rust server can also serve `dist/` directly. Precompress the release WASM with `gzip -kf dist/*.wasm` to save server CPU. Rooms live in memory; restarting the server ends all matches. No accounts, ranking or persistent queue are required.

## Solo practice

Choose **Practice** and select **Start practice**. The session is private, with no clock, scoring, guard rules or end limit. It uses the same server physics and sweeping as a match.

- In **House**, select **+ Red** or **+ Blue**, then tap empty ice to place rocks. Drag a rock to move it. Select **Remove** and tap a rock to take it off the ice, or use **Clear all rocks** in the menu.
- Select **Aim** and tap empty ice to set the broom. In **Shot**, choose **Red** or **Blue** before pulling back. Up to eight rocks of each color can be on the ice, including the delivery.
- When the rocks stop, House view returns with the resulting layout. Edit it or shoot again. Choose **Leave practice** in the menu to return to the lobby.

## Play

- Defaults are six stones per team, five ends. The random hammer throws second. Scoring gives the other team the hammer; blank ends preserve it. Ties go to extra ends.
- The suggested free guard period is `max(0, round(1.5 * rocks - 7))` total deliveries: two for six rocks, five for eight. The host can override it and toggle no-tick. A violation restores the previous layout and burns the delivery.
- The hammer icon marks last throw. Colored dots under each name are rocks remaining this end; gray dots are used deliveries, including misses. Tap the scoreboard to expand the end scores.
- A mint badge marks your throw and stays visible as your stone moves. The navy **Spectating** badge names the other player. You can watch their broom placement and sweeping. Your own aim returns on your next turn.
- Place the broom in House view. In Shot view, tap the floating arrow above the rock to switch between clockwise (CW) and counterclockwise (CCW). Pull backward from the stone, then release. Aim opposite your sideways pull. On default ice without sweeping, try 30% for a high guard, 50% for a close guard, 69% for tee weight and 80% for the backline. The top 20% covers heavier shots up to 6 m/s.
- In chase view, sweep back and forth. At full strength on default ice, straight strokes reduce drag by 20% and 45-degree diagonals reduce it by 5%. Up-right and down-left add rightward curl, with the opposite diagonal adding leftward curl. The effect peaks at 45 degrees. Contact ends sweeping.
- Each delivery gets 45 seconds. A timeout loses that rock; missing two of your own consecutive shots forfeits. Disconnects pause the shot clock but not moving stones. Each player gets a cumulative 90 seconds to reconnect in the same tab.

## Physics and live debug

Open the match menu and choose **Physics & debug**. Between shots, the host can change ice drag, base curl, maximum drag reduction from sweeping (carry) and how strongly diagonals change curl (steering). **Apply** updates both teams for this room. **Defaults** resets the draft; press **Apply** to use it. The shot clock keeps running in the menu.

Either player can toggle **Live debug** there or press **D**. During a delivery it shows server speed, spin, total curl and the contribution from sweeping in degrees per second, plus the percentage of drag saved. Positive rates mean clockwise or rightward. Contact ends the sweep effect.

## Architecture and checks

The server integrates the sheet at 120 Hz with two collision substeps, using the geometry and ice tuning from ecurl. It validates turn, shot revision, release bounds and sweep input. It sends 20 Hz compact millimetre motion packets while moving, plus state snapshots on transitions and once per second. The client interpolates between samples. Match rules and physics are in `server/src/game.rs`; room lifecycle and delivery timing live separately in `server/src/main.rs`.

## Maps

Choose **Lake** (the default), **Mars**, **NYC** or **Desert** under **Create** or **Practice**. The server stores the selection with the room and sends it to guests and reconnecting players. All maps use the same sheet dimensions and curling physics.

### Desert

![Delivery between burning wrecks in a desert district](previews/desert-shot.jpg)

The ice runs through the sand in a [fictional Middle Eastern district](previews/desert-valley.jpg). Wrecked tanks, a crashed helicopter and [piles of shattered masonry](previews/desert-rubble.jpg) flank the sheet. The mirror camera picks up the fires, smoke and afternoon sun.

Run `python3 tools/desert.py` with Python 3.10+, NumPy and Pillow to regenerate the scene. The generator bakes contact shading into vertex colors and generates matching color and normal maps for the weathered surfaces. If moving the wrecks, update the flame positions in `LakeAssets::desert` too.

### NYC · Broadway

![Delivery on the street beneath illuminated billboards](previews/nyc-shot.jpg)

A temporary curling sheet fills a [fictional block near Times Square](previews/nyc-valley.jpg). Neon boards frame a seven-meter-wide ice apron around the regulation sheet. Two cross streets open onto theater sidewalks lined with winter trees, benches and subway entrances. Steam rises through street grates beside the yellow [taxis](previews/nyc-taxi.jpg). The ice reflects the live scene. The street shader approximates reflections on paint, glass and pavement using the storefront texture.

Run `python3 tools/nyc.py` with Python 3.10+, NumPy and Pillow to regenerate the street mesh, shared taxi mesh and illustrated atlas. The generator uses macOS supplemental fonts or DejaVu Sans Bold and DejaVu Serif. The separate `assets/nyc/district.png` contains generated storefront and billboard artwork. If moving the cabs, update the pavement shadows in `assets/nyc/street.wesl` to match their positions in `client/src/lake.rs`.

### Mars · Ares Basin

![Mars delivery view with the rover, flag and Earth reflected in the ice](previews/mars.jpg)

A frozen channel winds through a [crater settlement](previews/mars-valley.jpg). The observatory glass reflects the sky, dust drifts along the banks and light from the beacons spills across the ice.

Rebuild the terrain, rovers, habitats and lighting textures with `blender --background --python tools/mars.py` using Blender 5.3. The generator traces sunlight and bank occlusion into `irradiance.png`. If the sun moves, update the direction in both `bake_ice` and `MARS_SUN` and rebuild the assets. The Rust client embeds the ice, sky and dust shaders in the versioned game download.

### Moonrise lake

![Moonrise lake in the native Bevy preview](previews/valley.jpg)

`client/src/lake.rs` composes the snow-covered shore, seeded woodland, cabin, low spotlights and warming area with Rust `bsn!` scenes. The ice shader uses the same side, tee, house and hog coordinates as the simulation. The lines and rings are paint on the lake, not a second plane or physical boards.

`assets/lake/ice.wesl` combines a baked normal field, scratches and air pockets, refracted depth layers, and a mirrored camera pass. Bevy 0.20's screen-space reflections require deferred rendering and are unavailable on WebGL 2. The mirror normally renders at 768 × 432 with 4× MSAA and shares the main camera's tree models. On touch browsers with a device pixel ratio of 2 or higher, the game uses a 384 × 216 mirror, disables MSAA on both cameras and halves each dimension of textures larger than 1024 pixels on either axis. The canvas and touch coordinates keep their native scale. Detailed trees switch to simpler meshes at 30 m on WebGL and crossfade from 27 to 33 m in native previews. The paint reflects less light than bare ice to keep the rings legible. `sky.wesl` animates the aurora over the stars and moon. `flurries.wesl` animates drifting snow in a single mesh. The overhead view suppresses the flurries and disables the reflection camera. `glow.wesl` draws light halos and chimney smoke. `fire.wesl` animates a pool of flame and spark particles in 3D above the logs, shared by the main and reflection cameras. The 3D models and textures are included; normal builds need neither Blender nor Python.

### Native preview

Run from the workspace root without the game server. Use **1–9**, **0** and **R** for lake, shot, fire, house, ice, cabin, valley, taxi, wreck, crash and rubble, and **Space** to save a PNG to the working directory. A view name and output path capture one frame and exit:

```sh
cargo run -p client --example lake
cargo run -p client --example lake -- shot shot.png
cargo run -p client --example lake -- mars shot mars.png
cargo run -p client --example lake -- nyc shot nyc.png
cargo run -p client --example lake -- nyc taxi taxi.png
cargo run -p client --example lake -- desert valley desert.png
```

[Delivery](previews/shot.jpg) · [Lake](previews/lake.jpg) · [Cabin](previews/cabin.jpg) · [Overhead](previews/house.jpg)

### Regenerate assets

Use Python with NumPy, SciPy and Pillow for the texture and forest generators, and Blender 5.3 for terrain, the cabin and props. Run `frost.py` before `shore.py`: its powder normal map is embedded in the exported shore. Use `python3 tools/frost.py --powder-only` to rebake just the snow texture. Regeneration replaces the corresponding assets.

```sh
python3 tools/frost.py
python3 tools/sky.py
python3 tools/aurora.py
python3 tools/forest.py
blender -b --factory-startup --python-exit-code 1 -P tools/shore.py
blender -b --factory-startup --python-exit-code 1 -P tools/fireside.py
blender -b --factory-startup --python-exit-code 1 -P tools/cabin.py
blender -b --factory-startup --python-exit-code 1 -P tools/outfitter.py
```

`blender/` contains the original editable rock and broom. The client tints the neutral `Handle` and `Lacquer` materials with team colors. The broom origin is the center of its pad. The rock is 195 mm tall with a 145 mm collision radius. Export manual changes before running `tools/equipment.py`, which regenerates both models, or `tools/studio.py`, which rebuilds the editable projects from GLBs. To export a project or render the combined preview:

```sh
blender -b blender/rock.blend --python-exit-code 1 -P tools/export.py
blender -b blender/broom.blend --python-exit-code 1 -P tools/export.py
blender -b --factory-startup --python-exit-code 1 -P tools/studio.py -- equipment
```

## Checks

Run `cargo test --workspace`, `cargo fmt --all -- --check` and `cargo clippy --workspace --all-targets`. For the browser test, install Python Playwright and its Chromium browser, start the server with a current `dist/`, then run `python3 tools/smoke.py 127.0.0.1:8080`. The smoke test uses Metal on macOS. Software WebGL can be too slow for the live shot clock.
