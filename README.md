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

For deployment, serve `dist/` and forward `/ws` to the same running game server via HTTPS with WebSocket upgrades enabled. The Rust server can also serve `dist/` directly. After each local release build, run `gzip -nkf dist/*.wasm dist/*.js dist/assets/*.glb dist/assets/*/*.glb` to save server CPU on downloads. The publish script handles compression automatically. Rooms live in memory and restarting the server ends all matches. No accounts, ranking or persistent queue are required.

## Solo practice

Choose **Practice** and select **Start practice**. The session is private, with no clock, scoring, guard rules or end limit. It uses the same server physics and sweeping as a match.

- In **House**, select **+ Red** or **+ Blue**, then tap empty ice to place rocks. Drag a rock to move it. Select **Remove** and tap a rock to take it off the ice, or use **Clear all rocks** in the menu.
- Select **Aim** and tap empty ice to set the broom. In **Shot**, choose **Red** or **Blue** before pulling back. On [phones](previews/nyc-mobile.jpg) and [tall screens](previews/kyoto-mobile.jpg), the color controls sit beside **House** and **Shot** to keep the skyline clear. Up to eight rocks of each color can be on the ice, including the delivery.
- When the rocks stop, House view returns with the resulting layout. Edit it or shoot again. Choose **Leave practice** in the menu to return to the lobby.

## Play

- Defaults are six stones per team, five ends. The random hammer throws second. Scoring gives the other team the hammer; blank ends preserve it. Ties go to extra ends.
- The suggested free guard period is `max(0, round(1.5 * rocks - 7))` total deliveries: two for six rocks, five for eight. The host can override it and toggle no-tick. A violation restores the previous layout and burns the delivery.
- The hammer icon marks last throw. Colored dots under each name are rocks remaining this end; gray dots are used deliveries, including misses. Tap the scoreboard to expand the end scores.
- A mint badge marks your throw and stays visible as your stone moves. The navy **Spectating** badge names the other player. You can watch their broom placement and sweeping. Your own aim returns on your next turn.
- Place the broom in House view. In Shot view, tap the floating arrow above the rock to switch between clockwise (CW) and counterclockwise (CCW). Pull backward from the stone, then release. Aim opposite your sideways pull. On default ice without sweeping, try 30% for a high guard, 50% for a close guard, 69% for tee weight and 80% for the backline. The top 20% covers heavier shots up to 6 m/s.
- In chase view, [sweep back and forth](previews/sweeping.webm). Both players see the ice briefly polish under the pad. At full strength on default ice, straight strokes reduce drag by 20% and 45-degree diagonals reduce it by 5%. Up-right and down-left add rightward curl, with the opposite diagonal adding leftward curl. The effect peaks at 45 degrees. Contact ends sweeping.
- Each delivery gets 45 seconds. A timeout loses that rock; missing two of your own consecutive shots forfeits. Disconnects pause the shot clock but not moving stones. Each player gets a cumulative 90 seconds to reconnect in the same tab.

## Physics and live debug

Open the match menu and choose **Physics & debug**. Between shots, the host can change ice drag, base curl, maximum drag reduction from sweeping (carry) and how strongly diagonals change curl (steering). **Apply** updates both teams for this room. **Defaults** resets the draft; press **Apply** to use it. The shot clock keeps running in the menu.

Either player can toggle **Live debug** there or press **D**. During a delivery it shows server speed, spin, total curl and the contribution from sweeping in degrees per second, plus the percentage of drag saved. Positive rates mean clockwise or rightward. Contact ends the sweep effect.

## Architecture and checks

The server integrates the sheet at 120 Hz with two collision substeps, using the geometry and ice tuning from ecurl. It validates turn, shot revision, release bounds and sweep input. It sends 20 Hz compact millimetre motion packets while moving, plus state snapshots on transitions and once per second. The client interpolates between samples. Match rules and physics are in `server/src/game.rs`; room lifecycle and delivery timing live separately in `server/src/main.rs`.

## Maps

[Watch all nine venues in 40 seconds at 1080p](previews/venues.webm) · [Desktop picker](previews/venues.png) · [Phone picker](previews/venues-mobile.jpg) · [Delivery and crowded house on all nine maps](previews/phone-gameplay.jpg)

Select **Change** beside the map under **Create** or **Practice**. Choose **Lake** (the default), **Mars**, **NYC**, **Desert**, **Kyoto**, **Alps**, **Rome**, **Atlantis** or **Eclipse**. The server stores the selection with the room and sends it to guests and reconnecting players. All maps use the same sheet dimensions and curling physics.

The picker uses small indexed thumbnails. Run `python3 tools/venues.py` with Pillow after refreshing the nine valley captures in `previews/`. The game loads the large landscape mesh and atlases only for the selected map. The [loading card](previews/rink-loading.jpg) reuses the preview. Its counter tracks required assets with all their dependencies loaded. A host can copy the room code while the rink loads. If an asset request fails, [Retry loading](previews/rink-retry.jpg) reloads the tab and uses its saved session to rejoin the room while it is still available.

### Eclipse · Volcanic caldera

![A solar eclipse over the basalt valley](previews/eclipse-valley.jpg)

The [delivery camera](previews/eclipse-shot.jpg) looks toward the corona beyond the crater. Molten channels run along the sides of the sheet, with broken basalt at the [ice edge](previews/eclipse-house.jpg). The ice reflects the sky and rising embers. The [phone layout](previews/eclipse-mobile.jpg) keeps the practice controls below the stone. During a [two-player delivery](previews/eclipse-match.jpg), tap the compact scoreboard to see full names and end scores.

Run `python3 tools/basalt.py` for the tileable albedo and packed normal and heat map, then `python3 tools/eclipse.py` for the geometry. Both scripts require Python 3.10+ and NumPy. The texture bake also requires Pillow. The landscape uses one indexed mesh for the cliffs, crater, lava falls and cinders. Keep `ECLIPSE_SUN` aligned with the light direction in `assets/eclipse/street.wesl`.

### Atlantis · Ocean observatory

![Manta rays above the tunnel](previews/atlantis-valley.jpg)

The [delivery view](previews/atlantis-shot.jpg) looks down an underwater glass gallery. Schools of fish pass through shafts of light above the reef. Table corals grow from the ruined columns and a travelling current bends the kelp tips while their roots stay fixed. The [manta view](previews/atlantis-manta.jpg) looks up through the glass at the rays. The shader flexes the wings and tail in body coordinates, then turns the whole animal along its path. The [overhead view](previews/atlantis-house.jpg) keeps the tunnel framing clear of the sheet. Compare the [match overhead](previews/atlantis-match.jpg) with the [spectator view during a sweep](previews/atlantis-sweep.jpg).

Run `python3 tools/atlantis.py`, `python3 tools/atlantis_water.py` and `python3 tools/caustics.py` with NumPy and Pillow. The four monochrome tiles in the first row of the material atlas store luminance in red, surface slopes in green and blue, and weathering masks in alpha. The water atlas packs light shafts and ripples. The ice uses a separate repeating texture baked by tracing ray deflections through a wave field.

### Rome · Imperial arena

![Gold wreaths and red banners against the arcade](previews/rome-valley.jpg)

The [view from the stands](previews/rome-arena.jpg) shows the tiered stone seating, stair aisles and windblown rooftop standards. Late sun passes through the arches and across the [house](previews/rome-house.jpg). The [delivery view](previews/rome-shot.jpg) shows the reflected banners and seated crowd. [Watch the spectators react](previews/rome-crowd.webm) when the player releases the stone and again as it crosses the far hog line. Each seat has independent timing, with both reactions animated in the arena vertex shader.

Run `python3 tools/rome.py` with Python 3.10+, NumPy and Pillow to rebuild the arena, material atlases and sunlight map. The generator calls `tools/rome_light.py` to project the static galleries and statues into a common sunlight mask for the ice and sand. The court texture also carries gallery-only sunlight for marble, wheel ruts and footprints from the four gates. Align the projection with `ROME_SUN` and the arcade in `assets/rome/street.wesl`.

### Kyoto · Momiji Valley

![A moonlit shrine framed by red maples](previews/kyoto-valley.jpg)

[Deliver a stone](previews/kyoto-shot.jpg) between rows of stone lanterns under a canopy of autumn maples. The [garden view](previews/kyoto-cabin.jpg) shows the ribbed paper lanterns and maple trunks up close. The shader tumbles two-sided leaves down to the stone path in world space, so their reflections follow the same motion. The light pools and their reflections follow the lamp positions along each bank. Once a minute, [five red-crowned cranes](previews/kyoto-cranes.jpg) cross the moon above the shrine. [Watch the flight from the ice](previews/kyoto-cranes.webm) to see the inner and outer wings flex separately.

Run `python3 tools/kyoto.py` with NumPy and Pillow to rebuild the scenery. The generator also runs `kyoto_moon.py` for the lunar surface and `kyoto_cranes.py` for the flock. The moon uses a linear monochrome map and shares the sky sampler. Atlas tile 4 (counting from zero) stores bark slopes in red and green and brightness in blue. Keep the lamp coordinates aligned with `LakeAssets::valley` and `assets/kyoto/street.wesl`.

### Alps · Glacier Express

![A red valley train crossing the high viaduct](previews/alps-valley.jpg)

Watch the [crossing in the browser game](previews/alps-train.webm). The [electric express](previews/alps-express.jpg) crosses the [glacial channel](previews/alps-shot.jpg) every 40 seconds. Above the viaduct, a [gondola](previews/alps-gondola.jpg) swings from its grip as it follows the sag of the cables on a one-minute round trip. Both vehicles move in the vertex shader, so the ice shows their motion without per-frame mesh uploads. The generator checks cabin clearance along the entire route.

Run `python3 tools/alps.py` with Python 3.10+, NumPy and Pillow to rebuild the valley and its two atlases. Keep the lighting direction in `assets/alps/street.wesl` aligned with `ALPS_SUN`.

### Desert

![Delivery between burning wrecks in a desert district](previews/desert-shot.jpg)

The ice runs through the sand in a [fictional Middle Eastern district](previews/desert-valley.jpg). Wrecked tanks, a crashed helicopter and [piles of shattered masonry](previews/desert-rubble.jpg) flank the sheet. The mirror camera picks up the fires, smoke and afternoon sun.

Run `python3 tools/desert.py` with Python 3.10+, NumPy and Pillow to regenerate the scene. The generator packs surface slopes, albedo and wear into two tileable maps. The sand texture stores branching masonry fractures in its alpha channel. The shader projects them onto broken concrete and plaster using the same texture lookup as the sand ripples. `tools/desert_light.py` bakes direct sun into vertex alpha, then records sunlight, ground contact and small gravel in `sunlight.png`. The banks and ice share this texture so shadows continue across the waterline. If moving the wrecks, match the points in the bake, `LakeAssets::desert` and `quarter.wesl`. Changing `DESERT_SUN` also requires updating the projection in the bake.

### NYC · Midtown

![Delivery under an Art Deco skyline](previews/nyc-shot.jpg)

A [fictional Midtown avenue](previews/nyc-valley.jpg) frames the curling sheet. Two [yellow cabs](previews/nyc-taxi.jpg) sit at opposite curbs. The [clock tower](previews/nyc-clock.jpg) has a raised bronze bezel and three moving hands. The dial starts at 10:10 and follows the client’s game clock. Across the upper floors, office lights vary by bay and window recesses shift with the viewing angle. A distant skyline fills the gap above the clock and reflects in the office windows and cab glass. [Wind carries rain](previews/nyc-night.webm) through the pools of light beneath the streetlamps. Water beads bend the reflections on nearby taxis. In the [overhead view](previews/nyc-house.jpg), rain ripples pick up the light from each curb and steam disperses above the grates. The ice reflects the live scene while the street shader approximates reflections using projected façades and a baked map of puddles and surface slopes.

Run `python3 tools/nyc.py` with Python 3.10+, NumPy and Pillow to regenerate the street, taxi and textures. The script packs the skyline from `tools/nyc_skyline.py` and the glass droplet normals into the existing street atlas. If moving the cabs, update the pavement shadows in `assets/nyc/street.wesl` to match their positions in `client/src/lake.rs`.

### Mars · Ares Basin

![Mars delivery view with the rover, flag and Earth reflected in the ice](previews/mars.jpg)

A frozen channel winds through a [crater settlement](previews/mars-valley.jpg). A meteor breaks up above the launch gantry. The stylized [Earth](previews/mars-orbit.jpg) turns once every six minutes. Clouds circle in five minutes, casting shadows over the ocean and dimming the city lights on the night side. The observatory glass reflects the sky and light from the beacons spills across the ice. Both [flags](previews/mars-flags.webm) share one cloth grid. The vertex shader pins the hoist and advances ripples across the fabric using the same clock for the main and reflected cameras. It derives smooth normals from the moving folds. The hem fades with distance to avoid flicker.

Run `python3 tools/earth.py` with NumPy and Pillow to bake the globe. Its linear RGBA texture packs biome, relief, city brightness and cloud density. Rebuild the terrain, rovers, habitats and lighting textures with `blender --background --python tools/mars.py` using Blender 5.3. The generator bakes color and relief for rock strata and station panels, then traces sunlight and bank occlusion into `irradiance.png`. After Blender exports, `tools/terrain_sections.py` separates the canyon walls and banks into independently culled sections while preserving the baked vertex attributes and shared textures. If moving the masts, match the attachment points in `ares_basin`. If the sun moves, update the direction in both `bake_ice` and `MARS_SUN` and rebuild the assets. The Rust client embeds the ice, sky and dust shaders in the versioned game download.

### Moonrise lake

![Moonrise lake in the native Bevy preview](previews/valley.jpg)

`client/src/lake.rs` composes the snow-covered shore, seeded woodland, cabin, low spotlights and warming area with Rust `bsn!` scenes. Lanterns mark a trail through the reeds, with layered aurora curtains above the alpine ridges. The ice shader uses the same side, tee, house and hog coordinates as the simulation. The lines and rings are paint on the lake, not a second plane or physical boards.

`assets/lake/ice.wesl` combines a baked normal field, scratches and air pockets, refracted depth layers, and a mirrored camera pass. Bevy 0.20's screen-space reflections require deferred rendering and are unavailable on WebGL 2. The reflection camera shares the main camera's tree models and uses 4× MSAA. Its texture adapts to the aspect ratio in six steps, from 384 × 576 in portrait to 1312 × 240 on super ultrawide displays. The shader uses the actual texture dimensions to align reflections as the window changes shape. On touch browsers with a device pixel ratio of 2 or higher, the game halves both mirror dimensions, disables MSAA on both cameras and halves each dimension of textures larger than 1024 pixels on either axis. The canvas and touch coordinates keep their native scale. Compact mode also halves shore prop textures larger than 256 pixels. Stationary compact cameras refresh the mirror at about 30 Hz. Movement or zoom updates the mirror immediately. Detailed trees switch to simpler meshes at 19 m on compact browsers, 30 m on other WebGL clients and crossfade from 27 to 33 m in native previews. The paint reflects less light than bare ice to keep the rings legible. `sky.wesl` animates the aurora over the stars and moon. `flurries.wesl` animates drifting snow in a single mesh. The overhead view suppresses the flurries and disables the reflection camera. `glow.wesl` draws light halos and chimney smoke. `fire.wesl` animates a pool of flame and spark particles in 3D above the logs, shared by the main and reflection cameras. The 3D models and textures are included; normal builds need neither Blender nor Python.

On NYC, Desert, Kyoto, Alps, Rome, Atlantis and Eclipse, `tools/mesh_export.py` splits the landscape after smoothing. The House camera draws only `house.glb` when its entire footprint fits inside the baked bounds. The file includes a 60 cm margin and objects that travel far from their starting positions. Wider overhead views and perspective cameras draw both sections with the same material. The Atlantis roof, fish and plankton stay in the outer section because the overhead shader hides them. The camera uses its projection to identify this cutaway at both practice and match heights. Narrow overhead views in NYC and Atlantis skip both meshes when only ice is visible. The split saves 63,610 to 206,033 triangles per standard overhead frame at the cost of one additional draw per full landscape pass. Each section has its own URL so concurrent mesh requests never need to decode the same landscape twice.

On every map, the ice shader uses the most recent half-second of broom positions to smooth reflections, soften scratches and catch light along the edge of a sweep. It checks the 16 stroke segments only inside their bounding rectangle. This visual effect uses the rendered broom pose and leaves the server simulation unchanged.

On the five sunlit maps, `assets/lake/penumbra.wesl` projects the stone and handle onto two triangles. The grip shadow rotates with the stone. Where available, a baked sunlight mask attenuates shadows in sheltered areas.

### Native preview

Run from the workspace root without the game server. Use **1–9** for lake, shot, fire, house, ice, cabin, valley, taxi and wreck. Use **0** for crash, **R** for rubble, **M** for manta, **O** for orbit, **G** for gondola, **E** for express, **T** for the clock tower, **A** for the Roman arena and **C** for the cranes. Press **Space** to save a PNG to the working directory. A view name and output path capture one 3200 × 1800 frame to an offscreen target and exit. The file dimensions are independent of desktop scaling. Append a time in seconds after the output path to freeze the animation clock for comparisons.

```sh
cargo run -p client --example lake
cargo run -p client --example lake -- shot shot.png
cargo run -p client --example lake -- mars shot mars.png
cargo run -p client --example lake -- mars orbit earth.png 270
cargo run -p client --example lake -- kyoto cranes cranes.png 12
cargo run -p client --example lake -- eclipse valley eclipse.png 6
cargo run -p client --example lake -- nyc shot nyc.png
cargo run -p client --example lake -- nyc taxi taxi.png
cargo run -p client --example lake -- nyc clock clock.png 24
cargo run -p client --example lake -- desert valley desert.png
cargo run -p client --example lake -- kyoto valley kyoto.png
cargo run -p client --example lake -- alps valley alps.png 2
cargo run -p client --example lake -- alps gondola gondola.png 7
cargo run -p client --example lake -- alps express express.png 0
cargo run -p client --example lake -- rome valley rome.png
cargo run -p client --example lake -- atlantis valley atlantis.png
cargo run -p client --example lake -- atlantis manta manta.png
```

[Delivery](previews/shot.jpg) · [Lake](previews/lake.jpg) · [Cabin](previews/cabin.jpg) · [Overhead](previews/house.jpg)

### Regenerate assets

Use Python with NumPy, SciPy and Pillow for the texture and forest generators, and Blender 5.3 for terrain, the cabin and props. Run `frost.py` before `shore.py`: its powder normal map is embedded in the exported shore. Use `python3 tools/frost.py --powder-only` to rebake just the snow texture. The fir and spruce meshes reference shared `needles.png` and `branches.png` atlases. Keep both beside the tree GLBs. Regeneration replaces the corresponding assets.

```sh
python3 tools/frost.py
python3 tools/sky.py
python3 tools/aurora.py
python3 tools/forest.py
blender -b --factory-startup --python-exit-code 1 -P tools/shore.py
blender -b --factory-startup --python-exit-code 1 -P tools/fireside.py
blender -b --factory-startup --python-exit-code 1 -P tools/cabin.py
blender -b --factory-startup --python-exit-code 1 -P tools/outfitter.py
python3 tools/lake_lod.py
```

The shore export runs `tools/terrain_sections.py` to give the mountains, reeds and snow separate camera bounds. The last step simplifies seven prop meshes for distant perspective views. It needs a C++ compiler and meshoptimizer sources. Set `MESHOPT_SRC` to the upstream `src` directory if the Cargo registry lacks `meshopt` 0.6.2. The client keeps the original materials, close-up meshes and overhead detail.

`blender/` contains the original editable rock and broom. The client tints the neutral `Handle` and `Lacquer` materials with team colors. Run `python3 tools/stone_lod.py` after rebuilding the stone. It samples the original profiles into two lighter meshes with the same finishes. One request loads both levels from `rock_lod.glb`. The camera estimates the diameter of each stone in physical pixels. As it shrinks, the game switches from 13,846 triangles to 4,586 at 64 pixels, then to 1,842 at 28 pixels. On approach or zoom it switches back above 32 and 72 pixels. These gaps prevent rapid switching near each threshold. The broom origin is the center of its pad. The rock is 195 mm tall with a 145 mm collision radius. Export manual changes before running `tools/equipment.py`, which regenerates both models, or `tools/studio.py`, which rebuilds the editable projects from GLBs. To export a project or render the combined preview:

```sh
blender -b blender/rock.blend --python-exit-code 1 -P tools/export.py
blender -b blender/broom.blend --python-exit-code 1 -P tools/export.py
blender -b --factory-startup --python-exit-code 1 -P tools/studio.py -- equipment
```

## Checks

Run `cargo test --workspace`, `cargo fmt --all -- --check` and `cargo clippy --workspace --all-targets`. For the browser test, install Python Playwright and its Chromium browser, start the server with a current `dist/`, then run `python3 tools/smoke.py 127.0.0.1:8080`. Append `--atlantis` to play the multiplayer match in Atlantis and check that both sides of the blue ring remain visible below the tunnel arches on desktop, phone and ultrawide displays. The smoke test uses Metal on macOS. Software WebGL can be too slow for the live shot clock.

Run `python3 tools/check_loading.py 127.0.0.1:8080 /tmp/loading` to stall an Atlantis mesh request and simulate a failed download in the browser. The check retries in touch practice and a desktop invitation, verifies the same room code after reload and counts ready messages.

Run `python3 tools/check_venues.py 127.0.0.1:8080 /tmp/matches --matches` to host a two-player game on each map. This checks 32 points per ring in the desktop, phone, ultrawide and restored desktop views. It also captures both players’ chase cameras. Use `--maps` to select a subset. The other layout options apply to practice only.

Run `python3 tools/check_venues.py 127.0.0.1:8080 /tmp/venues` to select each map in Chromium, capture the house, delivery and chase views, and print the frame rate and median WebGL triangle and draw counts. The report includes the cumulative number of asset requests and body bytes before and after HTTP decompression. These totals include the picker and shared assets, excluding the WASM and HTML. The Lake delivery check also verifies that each shared forest atlas and the prop bundle load once. With `--resize`, it checks that the distant sled and flask appear in delivery and the overhead view keeps the originals. Append `--maps kyoto alps` to limit the run. Use `--compact` to emulate a 390 × 780 touch display at 3× density. For this profile, compare `mean_triangles` because the mirror runs less frequently while aiming. Use `--resize` to check the live reflection viewport after switching to ultrawide, portrait and back during delivery. On split landscapes this also checks that each section loads once and that widening the House camera restores the outer section. Add `--crowded` to throw into a house containing 15 stones. Together, `--resize --crowded` also verifies the expected granite geometry on desktop and high-density touch viewports, including a full-detail shooter and distant stones in the same frame. Triangle counts include the reflection pass and UI. Compare runs on the same hardware and browser, since the display refresh rate can cap the frame rate.
