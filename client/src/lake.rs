use crate::{MainView, map::Map, physics};
use bevy::{
    asset::{RenderAssetUsages, uuid_handle},
    camera::{
        CameraUpdateSystems, RenderTarget,
        primitives::Aabb,
        visibility::{RenderLayers, VisibilityRange, VisibilitySystems},
    },
    core_pipeline::tonemapping::Tonemapping,
    ecs::system::SystemParam,
    gltf::{GltfMesh, GltfMeshName},
    image::{ImageAddressMode, ImageLoaderSettings, ImageSampler, ImageSamplerDescriptor},
    light::{CascadeShadowConfigBuilder, DirectionalLightShadowMap, NotShadowCaster},
    mesh::Indices,
    prelude::*,
    reflect::TypePath,
    render::render_resource::{AsBindGroup, PrimitiveTopology, TextureFormat},
    shader::{Shader, ShaderRef},
};
use std::f32::consts::{FRAC_PI_2, PI, TAU};

pub struct LakePlugin;

// Each landscape uses two baked atlases with a venue-specific shader.
macro_rules! landscape {
    ($material:ident, $path:literal, $vertex:expr $(, $signal:ident)?) => {
        #[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
        struct $material {
            #[texture(0)]
            #[sampler(1)]
            atlas: Handle<Image>,
            #[texture(2)]
            district: Handle<Image>,
            $(#[uniform(3)] $signal: Vec4,)?
        }

        impl Material for $material {
            fn vertex_shader() -> ShaderRef {
                if $vertex {
                    $path.into()
                } else {
                    ShaderRef::Default
                }
            }
            fn fragment_shader() -> ShaderRef {
                $path.into()
            }
        }
    };
}
landscape!(Broadway, "nyc/street.wesl", false, dial);
landscape!(Shrine, "kyoto/street.wesl", true);
landscape!(Glacier, "alps/street.wesl", true);
landscape!(Arena, "rome/street.wesl", true, reaction);
landscape!(Caldera, "eclipse/street.wesl", true);
landscape!(Ocean, "atlantis/street.wesl", true);

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Quarter {
    #[texture(0)]
    #[sampler(1)]
    grit: Handle<Image>,
    #[texture(2)]
    dunes: Handle<Image>,
    #[texture(3)]
    lightmap: Handle<Image>,
    #[uniform(4)]
    sun: Vec4,
}

impl Material for Quarter {
    fn fragment_shader() -> ShaderRef {
        "desert/quarter.wesl".into()
    }
}

const ICE_SHADER: Handle<Shader> = uuid_handle!("a262e61a-dd50-4e70-aa58-9ce1404f94f7");
const SKY_SHADER: Handle<Shader> = uuid_handle!("922f2a54-302b-4479-8204-b1a1a2233c64");

const DRIFT_SHADER: Handle<Shader> = uuid_handle!("c5e4d0f4-3698-442c-a4ff-f2d88b6751dd");

impl Plugin for LakePlugin {
    fn build(&self, app: &mut App) {
        // Keep map uniforms and shaders in the same versioned WASM download.
        // A cached lake-only shader cannot interpret Mars lighting.
        let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
        shaders
            .insert(
                ICE_SHADER.id(),
                Shader::from_wesl(include_str!("../../assets/lake/ice.wesl"), "lake/ice.wesl"),
            )
            .unwrap();
        shaders
            .insert(
                SKY_SHADER.id(),
                Shader::from_wesl(include_str!("../../assets/lake/sky.wesl"), "lake/sky.wesl"),
            )
            .unwrap();
        shaders
            .insert(
                DRIFT_SHADER.id(),
                Shader::from_wesl(
                    include_str!("../../assets/mars/drift.wesl"),
                    "mars/drift.wesl",
                ),
            )
            .unwrap();
        app.add_plugins((
            MaterialPlugin::<Flag>::default(),
            MaterialPlugin::<Penumbra>::default(),
            MaterialPlugin::<Quarter>::default(),
            MaterialPlugin::<Broadway>::default(),
            MaterialPlugin::<Glacier>::default(),
            MaterialPlugin::<Arena>::default(),
            MaterialPlugin::<Caldera>::default(),
            MaterialPlugin::<Ocean>::default(),
            MaterialPlugin::<Shrine>::default(),
        ))
        .add_plugins((
            MaterialPlugin::<Drift>::default(),
            MaterialPlugin::<Lake>::default(),
            MaterialPlugin::<Sky>::default(),
            MaterialPlugin::<Flurries>::default(),
            MaterialPlugin::<Rain>::default(),
            MaterialPlugin::<Campfire>::default(),
            MaterialPlugin::<Glow>::default(),
        ))
        .insert_resource(DirectionalLightShadowMap { size: 1024 })
        .add_systems(
            Update,
            (
                firelight,
                crowd_response,
                clock_hands,
                configure_scenery,
                register_props.run_if(resource_exists::<LakeProxies>),
                glaze_domes.run_if(resource_exists::<DomeGlass>),
            ),
        )
        .add_systems(
            PostUpdate,
            (
                house_visibility,
                prop_detail.run_if(resource_exists::<LakeProxies>),
            )
                .after(CameraUpdateSystems)
                .after(TransformSystems::Propagate)
                .before(VisibilitySystems::VisibilityPropagate),
        )
        .add_systems(
            PostUpdate,
            (mirror, polish_ice.run_if(resource_exists::<crate::Frame>))
                .after(crate::draw)
                .before(TransformSystems::Propagate),
        );
    }
}

/// Each landscape primitive owns its vertices. A shared material keeps
/// the animation and lighting identical on both sides of the cut.
struct Landscape([Handle<Mesh>; 2]);

impl Landscape {
    fn load(assets: &AssetServer, loading: &mut Vec<UntypedHandle>, path: &str) -> Self {
        // Separate URLs avoid fetching and decoding the entire GLB twice
        // when Bevy starts concurrent loads for different primitive labels.
        let outer = std::path::PathBuf::from(path);
        Self([outer.with_file_name("house.glb"), outer].map(|file| {
            let mesh: Handle<Mesh> = assets.load(
                GltfAssetLabel::Primitive {
                    mesh: 0,
                    primitive: 0,
                }
                .from_asset(file),
            );
            loading.push(mesh.clone().untyped());
            mesh
        }))
    }

    fn attach<M: Material>(self, root: &mut EntityCommands, material: Handle<M>) -> Entity {
        let [near, outer] = self.0;
        let parent = ChildOf(root.id());
        let mut commands = root.commands();
        let bank = commands
            .spawn((
                Mesh3d(near),
                MeshMaterial3d(material.clone()),
                NotShadowCaster,
                parent.clone(),
            ))
            .id();
        commands.spawn((
            Mesh3d(outer),
            MeshMaterial3d(material),
            NotShadowCaster,
            HouseCull::Outer,
            parent,
        ));
        bank
    }
}

#[derive(Component)]
enum HouseCull {
    Outer,
    Bank,
}

// tools/mesh_export.py includes an extra 60 cm around these limits for
// shader motion. Fall back to the complete landscape on wider screens.
fn house_only(camera: &Transform, projection: &Projection) -> bool {
    let Projection::Orthographic(lens) = projection else {
        return false;
    };
    let p = camera.translation;
    camera.forward().dot(Vec3::NEG_Y) > 0.999999
        && camera.up().dot(Vec3::NEG_Z) > 0.999999
        && p.x + lens.area.min.x >= -12.4
        && p.x + lens.area.max.x <= 12.4
        && p.z - lens.area.max.y >= -24.
        && p.z - lens.area.min.y <= -8.
}

// Broadway and Atlantis leave a seven-metre opening over solid ice.
// Allow a margin for the curb and animated exterior geometry.
fn ice_only(camera: &Transform, projection: &Projection) -> bool {
    let Projection::Orthographic(lens) = projection else {
        return false;
    };
    let p = camera.translation;
    house_only(camera, projection)
        && p.x + lens.area.min.x >= -3.25
        && p.x + lens.area.max.x <= 3.25
        && p.z - lens.area.max.y >= -22.7
        && p.z - lens.area.min.y <= -8.6
}

fn house_visibility(
    main: Single<(&Transform, &Projection), With<MainView>>,
    mut sections: Query<(&HouseCull, &mut Visibility)>,
) {
    let house = house_only(main.0, main.1);
    let ice = ice_only(main.0, main.1);
    for (section, mut visibility) in &mut sections {
        let hidden = match section {
            HouseCull::Outer => house,
            HouseCull::Bank => ice,
        };
        visibility.set_if_neq(if hidden {
            Visibility::Hidden
        } else {
            Visibility::Inherited
        });
    }
}

// The custom ice shader has no PBR shadow receiver. Project a soft
// silhouette on the ice only, without replaying the granite geometry.
#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Penumbra {
    #[uniform(0)]
    sun: Vec4,
    #[texture(1)]
    #[sampler(2)]
    lightmap: Handle<Image>,
}

impl Material for Penumbra {
    fn vertex_shader() -> ShaderRef {
        "lake/penumbra.wesl".into()
    }
    fn fragment_shader() -> ShaderRef {
        Self::vertex_shader()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Blend
    }
}

pub struct StoneLight(Option<(Handle<Mesh>, Handle<Penumbra>)>);

impl StoneLight {
    pub fn attach(&self, commands: &mut Commands, stone: Entity) {
        if let Some((plane, material)) = &self.0 {
            commands.spawn((
                Mesh3d(plane.clone()),
                MeshMaterial3d(material.clone()),
                Aabb::from_min_max(Vec3::splat(-1.), Vec3::splat(1.)),
                RenderLayers::layer(1),
                NotShadowCaster,
                ChildOf(stone),
            ));
        }
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Lake {
    #[texture(0)]
    #[sampler(1)]
    inclusions: Handle<Image>,
    #[texture(2)]
    glaze: Handle<Image>,
    #[texture(3)]
    #[sampler(4)]
    reflection: Handle<Image>,
    #[uniform(5)]
    lines: Vec4,
    #[uniform(6)]
    lights: [Vec4; 7],
    #[uniform(7)]
    mars: Vec4,
    #[texture(8)]
    irradiance: Handle<Image>,
    #[uniform(9)]
    strokes: Strokes,
}

impl Material for Lake {
    fn fragment_shader() -> ShaderRef {
        ICE_SHADER.into()
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Sky {
    #[texture(0)]
    #[sampler(1)]
    stars: Handle<Image>,
    #[texture(2)]
    atmosphere: Handle<Image>,
    #[uniform(3)]
    mars: Vec4,
}

impl Material for Sky {
    fn fragment_shader() -> ShaderRef {
        SKY_SHADER.into()
    }
}

#[derive(Resource)]
struct DomeGlass(Handle<Sky>);

fn glaze_domes(
    mut commands: Commands,
    glass: Res<DomeGlass>,
    parts: Query<(Entity, &bevy::gltf::GltfMaterialName), Added<bevy::gltf::GltfMaterialName>>,
) {
    for (entity, name) in &parts {
        if name.0 == "Observatory glass" {
            commands
                .entity(entity)
                .remove::<MeshMaterial3d<StandardMaterial>>()
                .insert(MeshMaterial3d(glass.0.clone()));
        }
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Drift {
    #[texture(0)]
    #[sampler(1)]
    dust: Handle<Image>,
    #[uniform(2)]
    sun: Vec4,
}

impl Material for Drift {
    fn fragment_shader() -> ShaderRef {
        DRIFT_SHADER.into()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Add
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Glow {
    #[uniform(0)]
    source: Vec4,
}

impl Material for Glow {
    fn fragment_shader() -> ShaderRef {
        "lake/glow.wesl".into()
    }
    fn alpha_mode(&self) -> AlphaMode {
        if self.source.w > 2.5 {
            AlphaMode::Blend
        } else {
            AlphaMode::Add
        }
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Flurries {}

impl Material for Flurries {
    fn vertex_shader() -> ShaderRef {
        "lake/flurries.wesl".into()
    }
    fn fragment_shader() -> ShaderRef {
        Self::vertex_shader()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Add
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Rain {}

impl Material for Rain {
    fn vertex_shader() -> ShaderRef {
        "nyc/rain.wesl".into()
    }
    fn fragment_shader() -> ShaderRef {
        Self::vertex_shader()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Add
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Campfire {}

impl Material for Campfire {
    fn vertex_shader() -> ShaderRef {
        "lake/fire.wesl".into()
    }
    fn fragment_shader() -> ShaderRef {
        Self::vertex_shader()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Add
    }
}

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Flag {}

impl Material for Flag {
    fn vertex_shader() -> ShaderRef {
        "mars/flag.wesl".into()
    }

    fn fragment_shader() -> ShaderRef {
        Self::vertex_shader()
    }
}

fn flag_cloth() -> Mesh {
    const COLS: u16 = 32;
    const ROWS: u16 = 10;
    let mut positions = Vec::new();
    let mut uv = Vec::new();
    let mut indices = Vec::new();
    for row in 0..=ROWS {
        for col in 0..=COLS {
            let u = f32::from(col) / f32::from(COLS);
            let v = f32::from(row) / f32::from(ROWS);
            positions.push([2.72 * u, -1.43 * v, 0.]);
            uv.push([u, v]);
            if row < ROWS && col < COLS {
                let a = row * (COLS + 1) + col;
                let b = a + COLS + 1;
                // Both sides must be visible in the ice and from the far house.
                indices.extend([a, b, a + 1, a + 1, b, b + 1, a + 1, b, a, b + 1, b, a + 1]);
            }
        }
    }
    Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::RENDER_WORLD,
    )
    .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
    .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uv)
    .with_inserted_indices(Indices::U16(indices))
}

// Each particle owns four corners. The vertex shaders advance the entire pool
// from the same clock in the main and reflected views.
fn particles(count: u16, center: impl Fn(f32) -> [f32; 3]) -> Mesh {
    let mut centers = Vec::new();
    let mut corners = Vec::new();
    let mut indices = Vec::new();
    for index in 0..count {
        let center = center(index as f32);
        let first = index * 4;
        centers.extend([center; 4]);
        corners.extend([[0., 0.], [1., 0.], [1., 1.], [0., 1.]]);
        indices.extend([first, first + 1, first + 2, first, first + 2, first + 3]);
    }
    Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::RENDER_WORLD,
    )
    .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, centers)
    .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, corners)
    .with_inserted_indices(Indices::U16(indices))
}

fn precipitation() -> Mesh {
    particles(3100, |sequence| {
        [
            36. * (sequence * 0.8191725).fract() - 18.8,
            12. * (sequence * 0.6710436).fract(),
            68. * (sequence * 0.5497005).fract() - 34.,
        ]
    })
}

fn campfire() -> Mesh {
    const FLAMES: u16 = 144;
    const SPARKS: u16 = 32;
    let count = FLAMES + SPARKS;
    let mut seeds = Vec::new();
    for i in 0..count {
        let phase = (i as f32 * 0.7548777).fract();
        seeds.extend([[phase, f32::from(i >= FLAMES)]; 4]);
    }
    particles(count, |i| {
        // XZ locates each source on the log bed. Y sets its rise distance.
        let angle = i * 2.399963;
        let radius = 0.37 * (i / f32::from(FLAMES)).fract().sqrt();
        let height = if i < f32::from(FLAMES) {
            1.1 - 1.65 * radius + 0.22 * (i * 0.317).fract()
        } else {
            1.3 + 1.45 * (i * 0.317).fract()
        };
        [radius * angle.cos(), height, radius * angle.sin()]
    })
    .with_inserted_attribute(Mesh::ATTRIBUTE_UV_1, seeds)
}

#[derive(Component)]
struct Mirror {
    compact: bool,
    // Accumulated seconds since the last static reflection update.
    elapsed: f32,
    overhead: bool,
}

// Leave space beyond the screen for the rippled reflection. A few fixed
// sizes keep dragging a window from allocating a new texture every frame.
fn mirror_size(compact: bool, aspect: f32) -> UVec2 {
    let (w, h) = if aspect <= 0.625 {
        (192, 288)
    } else if aspect <= 1. {
        (288, 264)
    } else if aspect <= 1.42 {
        (352, 232)
    } else if aspect <= 1.83 {
        (400, 208)
    } else if aspect <= 2.5 {
        (464, 176)
    } else if aspect <= 3.62 {
        (560, 144)
    } else {
        (656, 120)
    };
    UVec2::new(w, h) * if compact { 1 } else { 2 }
}

fn mirror_texture(size: UVec2) -> Image {
    Image::new_target_texture(size.x, size.y, TextureFormat::Rgba8UnormSrgb, None)
}

impl Mirror {
    fn refresh(&mut self, perspective: bool, moved: bool, delta: f32) -> bool {
        if !perspective {
            self.overhead = true;
            return false;
        }
        if !self.compact || self.overhead || moved {
            self.overhead = false;
            self.elapsed = 0.;
            return true;
        }
        // Keep ripples, flags and fire alive on a stationary phone camera,
        // without repeating a full scenery pass at 60 or 120 Hz.
        self.elapsed += delta;
        let period = 1. / 30.;
        if self.elapsed + 0.0001 < period {
            return false;
        }
        self.elapsed = (self.elapsed - period).clamp(0., period);
        true
    }
}

#[derive(Component)]
struct Hearth;

#[derive(Component)]
struct Halo;

// A lantern has physical depth. Keep its glow just in front of the lens
// while the camera moves, including when the view changes to overhead.
#[derive(Component)]
struct LampCenter(Vec3);

pub fn view_layers() -> RenderLayers {
    RenderLayers::layer(0).with(1)
}

// One direction for the sun disc, the shadow map and the highlight on the ice.
const MARS_SUN: Vec3 = Vec3::new(-0.79, 0.35, -1.);

const DESERT_SUN: Vec3 = Vec3::new(0.34, 0.38, -1.);
const ROME_SUN: Vec3 = Vec3::new(-0.33, 0.49, -1.);
const ECLIPSE_SUN: Vec3 = Vec3::new(0.05, 0.225, -1.);
const OCEAN_LIGHT: Vec3 = Vec3::new(0.3, 1., -0.4);
const ALPS_SUN: Vec3 = Vec3::new(-0.42, 0.53, -1.);
const KYOTO_MOON: Vec3 = Vec3::new(0.163, 0.253, -0.952);

pub fn fog(map: Map) -> DistanceFog {
    if matches!(map, Map::Rome | Map::Atlantis) {
        return DistanceFog {
            color: if map == Map::Rome {
                Color::srgb_u8(247, 185, 128)
            } else {
                Color::srgb_u8(11, 97, 127)
            },
            falloff: FogFalloff::ExponentialSquared { density: 0.009 },
            ..default()
        };
    }
    if map == Map::Eclipse {
        return DistanceFog {
            color: Color::srgb_u8(188, 111, 98),
            falloff: FogFalloff::ExponentialSquared { density: 0.006 },
            ..default()
        };
    }
    if map == Map::Alps {
        return DistanceFog {
            color: Color::srgb_u8(186, 221, 252),
            falloff: FogFalloff::ExponentialSquared { density: 0.006 },
            ..default()
        };
    }
    if map == Map::Desert {
        return DistanceFog {
            color: Color::srgb_u8(255, 192, 132),
            falloff: FogFalloff::ExponentialSquared { density: 0.014 },
            ..default()
        };
    }
    if map == Map::Mars {
        return DistanceFog {
            color: Color::srgb_u8(213, 122, 105),
            directional_light_color: Color::srgba(1., 0.78, 0.55, 0.15),
            directional_light_exponent: 15.,
            falloff: FogFalloff::ExponentialSquared { density: 0.008 },
        };
    }
    DistanceFog {
        color: Color::srgb_u8(61, 92, 141),
        falloff: FogFalloff::Exponential { density: 0.008 },
        ..default()
    }
}

type ReflectionView<'a> = (
    &'a mut Transform,
    &'a mut Projection,
    &'a mut Camera,
    &'a mut Mirror,
    &'a mut RenderTarget,
);
type LightSprite = (With<Halo>, Without<MainView>, Without<Mirror>);

fn mirror(
    main: Single<(&Transform, &Projection), With<MainView>>,
    time: Res<Time<Real>>,
    window: Single<&Window>,
    mut images: ResMut<Assets<Image>>,
    mut water: ResMut<Assets<Lake>>,
    mut mirrors: Query<ReflectionView, Without<MainView>>,
    mut halos: Query<(&mut Transform, Option<&LampCenter>), LightSprite>,
) {
    let (eye, projection) = *main;
    for (mut pose, mut lens, mut camera, mut cadence, mut target) in &mut mirrors {
        let mut moved = false;
        if let Projection::Perspective(main_lens) = projection {
            let flip = Vec3::new(1., -1., 1.);
            let next = Transform::from_translation(eye.translation * flip)
                .looking_to(*eye.forward() * flip, -*eye.up() * flip);
            moved = pose.set_if_neq(next);
            let size = mirror_size(cadence.compact, window.width() / window.height().max(1.));
            if let RenderTarget::Image(old) = &*target
                && images
                    .get(&old.handle)
                    .is_some_and(|image| image.size() != size)
            {
                let replacement = images.add(mirror_texture(size));
                for (_, ice) in water.iter_mut() {
                    if ice.reflection == old.handle {
                        ice.reflection = replacement.clone();
                    }
                }
                *target = RenderTarget::Image(replacement.into());
                moved = true;
            }
            if let Projection::Perspective(ref mut reflected) = *lens {
                moved |= reflected.fov != main_lens.fov;
                reflected.fov = main_lens.fov;
            }
        }
        camera.is_active = cadence.refresh(
            matches!(projection, Projection::Perspective(_)),
            moved,
            time.delta_secs(),
        );
    }
    for (mut pose, origin) in &mut halos {
        if let Some(center) = origin {
            let towards = if matches!(projection, Projection::Orthographic(_)) {
                Vec3::Y
            } else {
                (eye.translation - center.0).normalize_or_zero()
            };
            pose.translation = center.0 + 0.34 * towards;
        }
        pose.rotation = if matches!(projection, Projection::Orthographic(_)) {
            Quat::from_rotation_x(-FRAC_PI_2)
        } else {
            Quat::from_rotation_y(
                (eye.translation.x - pose.translation.x)
                    .atan2(eye.translation.z - pose.translation.z),
            )
        };
    }
}

#[derive(Default)]
struct Crowd {
    stone: Option<u64>,
    crossed: bool,
    last: Option<f64>,
}

impl Crowd {
    // The network can send many snapshots for one throw. Trigger each
    // response only once, even if a collision sends the rock back over the line.
    fn update(&mut self, stone: Option<(u64, f32)>, now: f64) -> Option<f32> {
        let id = stone.map(|(id, _)| id);
        let release = self.stone != id;
        if release {
            self.stone = id;
            self.crossed = false;
        }
        if let Some((_, z)) = stone {
            if !self.crossed && z >= physics::HOG {
                self.crossed = true;
                self.last = Some(now);
                return Some(1.);
            }
            if release {
                self.last = Some(now);
                return Some(0.53);
            }
        }
        // Clear the timestamp before the shader clock wraps back to it.
        if self.last.is_some_and(|start| now - start > 5.) {
            self.last = None;
            return Some(0.);
        }
        None
    }
}

// A half-second of pad travel, sampled at 32 Hz independently of display
// refresh. Slot zero bounds the affected pixels. Other slots hold endpoints.
const BRUSH_SAMPLES: usize = 16;
const EMPTY_STROKE: Vec4 = Vec4::splat(1000.);
type Strokes = [Vec4; BRUSH_SAMPLES + 1];

#[derive(Default)]
struct Polish {
    last: Option<Vec2>,
    tick: Option<u64>,
    path: Option<Strokes>,
}

impl Polish {
    fn sample(&mut self, pad: Option<Vec2>, tick: u64) -> Option<Strokes> {
        if pad.is_none() {
            self.last = None;
        }
        let elapsed = tick.saturating_sub(self.tick.unwrap_or(0));
        if elapsed == 0 && self.tick.is_some() {
            return None;
        }
        self.tick = Some(tick);
        let start = std::mem::replace(&mut self.last, pad);
        if self.path.is_none() && pad.is_none() {
            return None;
        }
        let mut path = [EMPTY_STROKE; BRUSH_SAMPLES + 1];
        if let Some(previous) = self.path {
            let shift = elapsed.min(BRUSH_SAMPLES as u64) as usize;
            path[1 + shift..].copy_from_slice(&previous[1..BRUSH_SAMPLES + 1 - shift]);
        }
        if let Some(end) = pad {
            // Never bridge pauses, missing network poses or camera resets.
            let begin = start
                .filter(|p| elapsed <= 3 && p.distance(end) < 0.85)
                .unwrap_or(end);
            path[1] = Vec4::new(begin.x, begin.y, end.x, end.y);
        }
        let mut lo = Vec2::INFINITY;
        let mut hi = Vec2::NEG_INFINITY;
        for segment in path[1..].iter().filter(|s| **s != EMPTY_STROKE) {
            lo = lo.min(segment.xy()).min(segment.zw());
            hi = hi.max(segment.xy()).max(segment.zw());
        }
        self.path = if lo.is_finite() {
            path[0] = Vec4::new(lo.x - 0.16, lo.y - 0.16, hi.x + 0.16, hi.y + 0.16);
            Some(path)
        } else {
            None
        };
        Some(path)
    }
}

fn polish_ice(
    session: Res<crate::network::Session>,
    frame: Res<crate::Frame>,
    time: Res<Time<Real>>,
    mut polish: Local<Polish>,
    mut water: ResMut<Assets<Lake>>,
) {
    // Read the same interpolated pose used to draw the broom for spectators.
    let i = 4 + 4 * crate::BROOM;
    let moving = session.state.as_ref().is_some_and(|s| s.game.moving);
    let pad = (moving && frame.0[i + 3] > 0.).then(|| Vec2::new(frame.0[i], -frame.0[i + 1]));
    if let Some(path) = polish.sample(pad, (time.elapsed_secs_f64() * 32.) as u64) {
        for (_, lake) in water.iter_mut() {
            lake.strokes = path;
        }
    }
}

#[cfg(test)]
mod polish_tests {
    use super::*;

    #[test]
    fn sweep_traces_expire_and_do_not_join_separate_strokes() {
        let mut polish = Polish::default();
        assert!(polish.sample(None, 10).is_none());
        let a = Vec2::new(-0.15, 2.);
        let b = Vec2::new(0.15, 1.9);
        polish.sample(Some(a), 11);
        assert!(polish.sample(Some(b), 11).is_none());
        let path = polish.sample(Some(b), 12).unwrap();
        assert_eq!(path[1].xy(), a);
        assert_eq!(path[1].zw(), b);
        assert!(path[0].xy().cmplt(a.min(b)).all() && path[0].zw().cmpgt(a.max(b)).all());
        polish.sample(None, 13);
        let next = polish.sample(Some(a), 14).unwrap();
        assert_eq!(next[1].xy(), next[1].zw());
        assert_eq!(next[3], path[1]);
        assert_eq!(
            polish.sample(None, 30).unwrap(),
            [EMPTY_STROKE; BRUSH_SAMPLES + 1]
        );
        assert!(polish.sample(None, 31).is_none());
    }
}

// Start at 10:10. Use the unwrapped game clock so the hands continue
// through the shader clock's hourly reset and fixed-time previews agree.
fn clock_angles(seconds: u64) -> Vec4 {
    let t = ((seconds + 36600) % 43200) as f32;
    Vec4::new(
        TAU * t / 43200.,
        TAU * (t % 3600.) / 3600.,
        TAU * (t % 60.) / 60.,
        0.,
    )
}

fn clock_hands(time: Res<Time>, mut streets: ResMut<Assets<Broadway>>) {
    if streets.is_empty() {
        return;
    }
    let angles = clock_angles(time.elapsed().as_secs());
    if streets.iter().any(|(_, street)| street.dial != angles) {
        for (_, street) in streets.iter_mut() {
            street.dial = angles;
        }
    }
}

fn crowd_response(
    session: Res<crate::network::Session>,
    time: Res<Time>,
    mut crowd: Local<Crowd>,
    mut arenas: ResMut<Assets<Arena>>,
) {
    if arenas.is_empty() {
        return;
    }
    let delivered = session.state.as_ref().and_then(|state| {
        let game = &state.game;
        if !game.moving || state.map != Map::Rome {
            return None;
        }
        let id = game.delivered?;
        game.stones.iter().find(|s| s.id == id).map(|s| (id, s.z))
    });
    if let Some(strength) = crowd.update(delivered, time.elapsed_secs_f64()) {
        for (_, arena) in arenas.iter_mut() {
            arena.reaction = Vec4::new(
                time.elapsed_secs_wrapped(),
                strength,
                time.wrap_period().as_secs_f32(),
                0.,
            );
        }
    }
}

fn firelight(time: Res<Time>, mut fires: Query<&mut PointLight, With<Hearth>>) {
    let seconds = time.elapsed_secs();
    for mut light in &mut fires {
        light.intensity = 78000.
            + 2130. * (seconds * 15.).sin()
            + 1950. * (seconds * 9.5).sin()
            + 1080. * (seconds * 35.).sin();
    }
}

#[derive(SystemParam)]
pub struct LakeAssets<'w, 's> {
    window: Single<'w, 's, &'static Window>,
    meshes: ResMut<'w, Assets<Mesh>>,
    camera: Query<'w, 's, &'static mut DistanceFog, With<MainView>>,
    images: ResMut<'w, Assets<Image>>,
    water: ResMut<'w, Assets<Lake>>,
    skies: ResMut<'w, Assets<Sky>>,
    penumbra: ResMut<'w, Assets<Penumbra>>,
    flags: ResMut<'w, Assets<Flag>>,
    quarter: ResMut<'w, Assets<Quarter>>,
    arena: ResMut<'w, Assets<Arena>>,
    caldera: ResMut<'w, Assets<Caldera>>,
    ocean: ResMut<'w, Assets<Ocean>>,
    glacier: ResMut<'w, Assets<Glacier>>,
    shrine: ResMut<'w, Assets<Shrine>>,
    street: ResMut<'w, Assets<Broadway>>,
    drift: ResMut<'w, Assets<Drift>>,
    flurries: ResMut<'w, Assets<Flurries>>,
    rain: ResMut<'w, Assets<Rain>>,
    glow: ResMut<'w, Assets<Glow>>,
    fire: ResMut<'w, Assets<Campfire>>,
}

fn prop(handle: Handle<WorldAsset>, at: Vec3, angle: f32, size: f32) -> impl Scene {
    bsn! {
        WorldAssetRoot(handle)
        Transform { translation: at, rotation: Quat::from_rotation_y(angle), scale: Vec3::splat(size) }
    }
}

// One download shares the original materials and textures. Primitive
// order follows tools/lake_lod.py, with a separate cutoff for small items.
#[derive(Resource)]
struct LakeProxies(Handle<GltfMesh>);

#[derive(Component)]
struct LakeProp {
    original: Handle<Mesh>,
    index: usize,
    cutoff: f32,
}

fn register_props(
    mut commands: Commands,
    added: Query<(Entity, &Mesh3d, &GltfMeshName), Added<GltfMeshName>>,
) {
    for (id, mesh, name) in &added {
        let (index, cutoff) = match name.0.as_str() {
            "flask" => (0, 4.),
            "skis" => (1, 12.),
            "sled" => (2, 10.),
            "bench" => (3, 12.),
            "logs" => (4, 9.),
            "firepit" => (5, 10.),
            "spotlight" => (6, 6.),
            _ => continue,
        };
        commands.entity(id).insert(LakeProp {
            original: mesh.0.clone(),
            index,
            cutoff,
        });
    }
}

fn prop_detail(
    view: Single<(&Transform, &Projection), With<MainView>>,
    proxies: Res<LakeProxies>,
    assets: Res<Assets<GltfMesh>>,
    meshes: Res<Assets<Mesh>>,
    mut props: Query<(&GlobalTransform, &LakeProp, &mut Mesh3d)>,
) {
    let Some(model) = assets.get(&proxies.0) else {
        return;
    };
    let (eye, projection) = *view;
    for (world, prop, mut mesh) in &mut props {
        let Some(proxy) = model.primitives.get(prop.index) else {
            continue;
        };
        // Half the vertical world span at the prop. A narrow lens or
        // close camera restores bevels, stitching and metal fittings.
        let span = match projection {
            Projection::Perspective(lens) => {
                eye.translation.distance(world.translation()) * (lens.fov * 0.5).tan()
            }
            _ => 0.,
        };
        let cutoff = if mesh.0 == proxy.mesh {
            prop.cutoff * 0.85
        } else {
            prop.cutoff
        };
        let wanted = if span > cutoff && meshes.contains(&proxy.mesh) {
            &proxy.mesh
        } else {
            &prop.original
        };
        if mesh.0 != *wanted {
            mesh.0 = wanted.clone();
        }
    }
}

fn spotlight(model: Handle<WorldAsset>, at: Vec3, lens: Vec3, aim: Vec3) -> impl Scene {
    let bearing = (aim.x - at.x).atan2(aim.z - at.z);
    let direction = Transform::from_translation(lens)
        .looking_at(aim, Vec3::Y)
        .rotation;
    bsn! {
        #IceLight Transform Visibility
        Children [
            @prop(model, at, bearing, 1.)
            --
            SpotLight {
                color: Color::srgb_u8(255, 237, 210), intensity: 81000., radius: 0.11,
                range: 10.3, inner_angle: 0.36, outer_angle: 0.88
            }
            Transform { translation: lens, rotation: direction }
        ]
    }
}

const CABIN: Vec3 = Vec3::new(-10.9, 0.62, -11.5);
const PORCH_YAW: f32 = 1.03;
const FIRE: Vec3 = Vec3::new(5.47, 0.07, -13.6);

fn cabin(
    lodge: Handle<WorldAsset>,
    sled: Handle<WorldAsset>,
    skis: Handle<WorldAsset>,
) -> impl Scene {
    bsn! {
        #NorthShore Transform { translation: CABIN, rotation: Quat::from_rotation_y(PORCH_YAW) } Visibility
        Children [
            WorldAssetRoot(lodge)
            --
            @prop(sled, Vec3::new(-2.05, -0.013, 3.66), 0.14, 1.)
            --
            @prop(skis, Vec3::new(1.86, -0.065, 3.36), -0.17, 1.)
            --
            PointLight { color: Color::srgb_u8(255, 173, 92), intensity: 62000., radius: 0.24, range: 7. }
            Transform { translation: Vec3::new(-0.94, 2.19, 3.38) }
            --
            PointLight { color: Color::srgb_u8(255, 173, 92), intensity: 62000., radius: 0.24, range: 7. }
            Transform { translation: Vec3::new(0.94, 2.19, 3.38) }
            --
            PointLight { color: Color::srgb_u8(255, 155, 64), intensity: 39500., radius: 0.62, range: 6. }
            Transform { translation: Vec3::new(-3.85, 1.87, -0.44) }
            --
            PointLight { color: Color::srgb_u8(255, 166, 72), intensity: 19300., radius: 0.55, range: 4. }
            Transform { translation: Vec3::new(0., 4.02, 2.28) }
        ]
    }
}

fn camp(
    pit: Handle<WorldAsset>,
    bench: Handle<WorldAsset>,
    logs: Handle<WorldAsset>,
    flask: Handle<WorldAsset>,
) -> impl Scene {
    bsn! {
        #WarmingPlace Transform { translation: FIRE } Visibility
        Children [
            WorldAssetRoot(pit)
            --
            #TeaBreak Transform { translation: Vec3::new(0.48, -0.012, -1.76), rotation: Quat::from_rotation_y(-0.24) } Visibility
            Children [
                @prop(bench.clone(), Vec3::ZERO, 0., 1.)
                --
                @prop(flask, Vec3::new(0.51, 0.471, 0.), 0.06, 1.)
            ]
            --
            @prop(bench, Vec3::new(1.85, -0.012, 0.42), -1.82, 1.)
            --
            @prop(logs, Vec3::new(-0.89, -0.012, -2.57), -0.35, 1.)
        ]
    }
}

#[derive(Component, Clone, Copy)]
enum Scenery {
    NearTree,
    FarTree,
    Background,
}

fn tree_ranges(webgl: bool, compact: bool) -> [VisibilityRange; 2] {
    // Bevy 0.20.1's dither shader expects a 1024-byte uniform at binding 14
    // on WebGL2, but the pipeline declares 16 bytes. Abrupt ranges use CPU culling only.
    let transition = if compact {
        19.0..19.0
    } else if webgl {
        30.0..30.0
    } else {
        27.0..33.0
    };
    [
        VisibilityRange {
            end_margin: transition.clone(),
            ..default()
        },
        VisibilityRange {
            start_margin: transition,
            end_margin: 150.0..150.0,
            ..default()
        },
    ]
}

// Render layers, LOD ranges and shadow flags apply to mesh children, not scene roots.
fn configure_scenery(
    mut commands: Commands,
    meshes: Query<Entity, Added<Mesh3d>>,
    parents: Query<&ChildOf>,
    scenery: Query<&Scenery>,
) {
    if meshes.is_empty() {
        return;
    }
    let [near, far] = tree_ranges(cfg!(target_arch = "wasm32"), crate::compact_rendering());
    for entity in &meshes {
        let Some(kind) = parents
            .iter_ancestors(entity)
            .find_map(|id| scenery.get(id).ok())
        else {
            continue;
        };
        let mut mesh = commands.entity(entity);
        mesh.insert(NotShadowCaster);
        // Both cameras see layer 0. Only the main camera sees the ice on layer 1.
        match kind {
            Scenery::NearTree => {
                mesh.insert(near.clone());
            }
            Scenery::FarTree => {
                mesh.insert(far.clone());
            }
            Scenery::Background => {}
        }
    }
}

fn woodland(
    commands: &mut Commands,
    root: Entity,
    fir: [Handle<WorldAsset>; 2],
    spruce: [Handle<WorldAsset>; 2],
    line: Handle<WorldAsset>,
) {
    let mut seed = 62131_u32;
    let mut random = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed as f32 / u32::MAX as f32
    };
    let mut place = |model, kind: Scenery, at, yaw, scale| {
        commands
            .spawn_scene(prop(model, at, yaw, scale))
            .insert((kind, ChildOf(root)));
    };
    for side in [-1., 1.] {
        let mut plant = |tree: &[Handle<WorldAsset>; 2], at, yaw, scale| {
            place(tree[0].clone(), Scenery::NearTree, at, yaw, scale);
            place(tree[1].clone(), Scenery::FarTree, at, yaw, scale);
        };
        for index in -6..=6 {
            let along_valley = if side > 0. && (-4..=-3).contains(&index) {
                3.4
            } else {
                0.
            };
            let mut across = side * (10.7 + random() * 6.5 + along_valley);
            let along = index as f32 * 4.38 + 2.65 * random();
            let local = Quat::from_rotation_y(-PORCH_YAW) * (Vec3::new(across, 0., along) - CABIN);
            if local.x.abs() < 6.2 && local.z.abs() < 6.3 {
                across = -19.8 - 1.6 * (index as f32).sin();
            }
            let tree = if random() > 0.48 { &fir } else { &spruce };
            let at = Vec3::new(across, -0.33, along);
            let yaw = random() * TAU;
            let scale = 0.54 + 0.86 * random();
            plant(tree, at, yaw, scale);
        }
        for index in -3..=3 {
            let across = index as f32 * 4.66 + 2.4 * random();
            let along = side * (31. + 6. * random());
            if side < 0. && (2.0..14.0).contains(&across) {
                continue;
            }
            let tree = if random() > 0.5 { &fir } else { &spruce };
            let at = Vec3::new(across, -0.23, along);
            let yaw = random() * TAU;
            let scale = 0.47 + random() * 0.72;
            plant(tree, at, yaw, scale);
        }
        for index in -1..=1 {
            let along = index as f32 * 32.;
            place(
                line.clone(),
                Scenery::Background,
                Vec3::new(side * 24., 0.4, along),
                -side * FRAC_PI_2,
                1.13,
            );
            place(
                line.clone(),
                Scenery::Background,
                Vec3::new(along, if index == 0 { -4.6 } else { 0.6 }, side * 51.),
                if side < 0. { 0. } else { PI },
                1.0,
            );
        }
    }
}

fn repeating(
    assets: &AssetServer,
    loading: &mut Vec<UntypedHandle>,
    path: &'static str,
    srgb: bool,
) -> Handle<Image> {
    let handle: Handle<Image> = assets
        .load_builder()
        .with_settings(move |settings: &mut ImageLoaderSettings| {
            settings.is_srgb = srgb;
            settings.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
                address_mode_u: ImageAddressMode::Repeat,
                address_mode_v: ImageAddressMode::Repeat,
                ..ImageSamplerDescriptor::linear()
            });
        })
        .load(path);
    loading.push(handle.clone().untyped());
    handle
}

impl LakeAssets<'_, '_> {
    fn moonrise(
        &mut self,
        commands: &mut Commands,
        assets: &AssetServer,
        loading: &mut Vec<UntypedHandle>,
    ) -> (Entity, [Vec4; 7]) {
        let mut load = |name: &str| {
            let handle: Handle<WorldAsset> =
                assets.load(GltfAssetLabel::Scene(0).from_asset(format!("lake/{name}.glb")));
            loading.push(handle.clone().untyped());
            handle
        };
        let root = commands
            .spawn_scene(bsn! {
                #Moonrise Transform Visibility
                Children [
                    @camp(load("firepit"), load("bench"), load("logs"), load("flask"))
                    --
                    @cabin(load("cabin"), load("sled"), load("skis"))
                ]
            })
            .id();
        commands.spawn((
            WorldAssetRoot(load("shore")),
            Scenery::Background,
            ChildOf(root),
        ));
        woodland(
            commands,
            root,
            [load("fir"), load("fir_lod")],
            [load("spruce"), load("spruce_lod")],
            load("treeline"),
        );
        commands.spawn((
            Mesh3d(self.meshes.add(precipitation())),
            MeshMaterial3d(self.flurries.add(Flurries {})),
            HouseCull::Outer,
            RenderLayers::layer(1),
            NotShadowCaster,
            ChildOf(root),
        ));
        let fixture = load("spotlight");
        let proxies: Handle<GltfMesh> =
            assets.load(GltfAssetLabel::Mesh(0).from_asset("lake/props_lod.glb"));
        loading.push(proxies.clone().untyped());
        commands.insert_resource(LakeProxies(proxies));
        let mut lights = [Vec4::ZERO; 7];
        let halo = self.meshes.add(Rectangle::new(3.3, 3.3));
        let glare = self.glow.add(Glow {
            source: Vec4::new(0.78, 0.68, 0.52, 0.),
        });
        for (index, slot) in lights[..6].iter_mut().enumerate() {
            let side = if index % 2 == 0 { -1. } else { 1. };
            let end = (index / 2) as f32 - 1.;
            let at = Vec3::new(side * 4.45, 0.018, end * 19.8);
            let aim = Vec3::Z * end * physics::TEE;
            let lens = at + Vec3::Y * 0.435 + (aim - at).normalize() * 0.15;
            commands
                .spawn_scene(spotlight(fixture.clone(), at, lens, aim))
                .insert(ChildOf(root));
            *slot = lens.extend(aim.z);
            commands.spawn((
                Halo,
                Mesh3d(halo.clone()),
                MeshMaterial3d(glare.clone()),
                Transform::from_translation(lens).with_scale(Vec3::splat(0.54)),
                NotShadowCaster,
                ChildOf(root),
            ));
        }
        let cabin_rotation = Quat::from_rotation_y(PORCH_YAW);
        let lamplight = self.glow.add(Glow {
            source: Vec4::new(1.65, 0.65, 0.126, 0.),
        });
        // See trail() in tools/shore.py. Brass lanterns share one mesh with
        // the undergrowth. Only their six pools of light change with the view.
        for (x, z) in [
            (-5.2, 15.65),
            (5.4, 11.9),
            (-5.22, 2.9),
            (5.2, -4.1),
            (-5.38, -20.2),
            (5.2, -21.7),
        ] {
            let at = Vec3::new(x, 1.34, z);
            commands.spawn((
                Halo,
                Mesh3d(halo.clone()),
                MeshMaterial3d(lamplight.clone()),
                Transform::from_translation(at),
                NotShadowCaster,
                ChildOf(root),
            ));
            commands.spawn((
                PointLight {
                    color: Color::srgb_u8(255, 163, 76),
                    intensity: 65000.,
                    radius: 0.25,
                    range: 4.6,
                    ..default()
                },
                Transform::from_translation(at),
                ChildOf(root),
            ));
        }
        for side in [-0.939, 0.939] {
            let at = CABIN + cabin_rotation * Vec3::new(side, 2.188, 3.27);
            commands.spawn((
                Halo,
                Mesh3d(halo.clone()),
                MeshMaterial3d(lamplight.clone()),
                Transform::from_translation(at),
                NotShadowCaster,
                ChildOf(root),
            ));
        }
        let chimney = CABIN + cabin_rotation * Vec3::new(-1.93, 6.32, -0.55);
        commands.spawn((
            Halo,
            Mesh3d(self.meshes.add(Rectangle::new(5., 5.))),
            MeshMaterial3d(self.glow.add(Glow {
                source: Vec4::new(0.4, 0.53, 0.72, 2.),
            })),
            Transform::from_translation(chimney + Vec3::Y * 2.4),
            NotShadowCaster,
            ChildOf(root),
        ));
        let flame = FIRE + Vec3::Y * 0.74;
        lights[6] = flame.extend(0.);
        commands.spawn((
            Hearth,
            PointLight {
                color: Color::srgb_u8(255, 130, 47),
                radius: 0.38,
                range: 8.,
                ..default()
            },
            Transform::from_translation(flame),
            ChildOf(root),
        ));
        commands.spawn((
            Mesh3d(self.meshes.add(campfire())),
            // Include the full flight of windblown sparks in frustum culling.
            Aabb::from_min_max(Vec3::new(-1., -0.4, -1.5), Vec3::new(2., 3., 1.)),
            MeshMaterial3d(self.fire.add(Campfire {})),
            Transform::from_translation(FIRE + Vec3::Y * 0.16),
            NotShadowCaster,
            ChildOf(root),
        ));
        commands.insert_resource(ClearColor(Color::srgb_u8(61, 94, 138)));
        commands.insert_resource(GlobalAmbientLight {
            color: Color::srgb_u8(130, 175, 255),
            brightness: 238.,
            ..default()
        });
        commands.spawn((
            DirectionalLight {
                illuminance: 4480.,
                color: Color::srgb_u8(154, 213, 255),
                shadow_maps_enabled: true,
                ..default()
            },
            Transform::from_xyz(4., 6., -10.).looking_at(Vec3::ZERO, Vec3::Y),
            CascadeShadowConfigBuilder {
                num_cascades: 1,
                maximum_distance: 24.,
                ..default()
            }
            .build(),
            ChildOf(root),
        ));
        (root, lights)
    }

    fn ares_basin(
        &mut self,
        commands: &mut Commands,
        assets: &AssetServer,
        loading: &mut Vec<UntypedHandle>,
    ) -> Entity {
        let terrain: Handle<WorldAsset> =
            assets.load(GltfAssetLabel::Scene(0).from_asset("mars/ares-basin.glb"));
        loading.push(terrain.clone().untyped());
        let root = commands
            .spawn((
                Name::new("Ares Basin"),
                Transform::default(),
                Visibility::default(),
            ))
            .id();
        commands.spawn((WorldAssetRoot(terrain), ChildOf(root)));
        commands.insert_resource(GlobalAmbientLight {
            color: Color::srgb_u8(175, 200, 255),
            brightness: 480.,
            ..default()
        });
        commands.spawn((
            DirectionalLight {
                illuminance: 16500.,
                color: Color::srgb_u8(255, 194, 139),
                shadow_maps_enabled: true,
                ..default()
            },
            Transform::from_translation(MARS_SUN).looking_at(Vec3::ZERO, Vec3::Y),
            CascadeShadowConfigBuilder {
                num_cascades: 1,
                maximum_distance: 31.,
                ..default()
            }
            .build(),
            ChildOf(root),
        ));
        // Mars mast positions in tools/mars.py, converted from Blender Z-up.
        let cloth = self.meshes.add(flag_cloth());
        let fabric = self.flags.add(Flag {});
        for (x, z, yaw) in [(4.38, 6., -0.42), (-5.7, -22., 0.19)] {
            commands.spawn((
                Mesh3d(cloth.clone()),
                MeshMaterial3d(fabric.clone()),
                Transform::from_xyz(x, 4.6, z).with_rotation(Quat::from_rotation_y(yaw)),
                Aabb::from_min_max(Vec3::new(0., -1.7, -0.35), Vec3::new(2.72, 0.14, 0.35)),
                NotShadowCaster,
                ChildOf(root),
            ));
        }
        // Cool light reflected by the ice onto the two vehicles.
        for (x, z) in [(-3., 14.), (3., -16.)] {
            commands.spawn((
                PointLight {
                    intensity: 134_000.,
                    range: 10.,
                    radius: 1.8,
                    color: Color::srgb_u8(168, 219, 255),
                    ..default()
                },
                Transform::from_xyz(x, 4.6, z),
                ChildOf(root),
            ));
        }
        // Pools of light just outside each airlock.
        for (x, z) in [(11., 0.), (11.8, -10.4), (-11.55, -7.), (-6.7, -23.2)] {
            commands.spawn((
                PointLight {
                    intensity: 32_000.,
                    range: 5.,
                    radius: 0.48,
                    color: Color::srgb_u8(255, 169, 87),
                    ..default()
                },
                Transform::from_xyz(x, 3.6, z),
                ChildOf(root),
            ));
        }
        let halo = self.meshes.add(Rectangle::new(1.48, 1.48));
        let cyan = self.glow.add(Glow {
            source: Vec4::new(0.21, 0.76, 1., 0.),
        });
        for x in [-4.4, 4.4] {
            for z in [-19., -12., -4., 4., 15., 19.] {
                let at = Vec3::new(x, 0.8, z);
                commands.spawn((
                    PointLight {
                        intensity: 2600.,
                        range: 2.35,
                        radius: 0.19,
                        color: Color::srgb_u8(111, 208, 255),
                        ..default()
                    },
                    Transform::from_translation(at),
                    ChildOf(root),
                ));
                commands.spawn((
                    Halo,
                    Mesh3d(halo.clone()),
                    MeshMaterial3d(cyan.clone()),
                    Transform::from_translation(at),
                    NotShadowCaster,
                    ChildOf(root),
                ));
            }
        }
        root
    }

    fn desert(
        &mut self,
        commands: &mut Commands,
        assets: &AssetServer,
        loading: &mut Vec<UntypedHandle>,
        lightmap: Handle<Image>,
    ) -> Entity {
        let sections = Landscape::load(assets, loading, "desert/quarter.glb");
        let grit = repeating(assets, loading, "desert/grit.png", false);
        let dunes = repeating(assets, loading, "desert/relief.png", false);
        let root = commands
            .spawn((
                Name::new("Desert"),
                Transform::default(),
                Visibility::default(),
            ))
            .id();
        sections.attach(
            &mut commands.entity(root),
            self.quarter.add(Quarter {
                grit,
                dunes,
                lightmap,
                sun: DESERT_SUN.normalize().extend(0.),
            }),
        );
        commands.insert_resource(GlobalAmbientLight {
            color: Color::srgb_u8(190, 208, 255),
            brightness: 570.,
            ..default()
        });
        commands.spawn((
            DirectionalLight {
                illuminance: 20000.,
                color: Color::srgb_u8(255, 195, 132),
                shadow_maps_enabled: true,
                ..default()
            },
            Transform::from_translation(DESERT_SUN).looking_at(Vec3::ZERO, Vec3::Y),
            CascadeShadowConfigBuilder {
                num_cascades: 1,
                maximum_distance: 45.,
                ..default()
            }
            .build(),
            ChildOf(root),
        ));
        let flame = self.meshes.add(campfire());
        let fire = self.fire.add(Campfire {});
        let column = self.meshes.add(Rectangle::new(1., 1.));
        let smoke = self.glow.add(Glow {
            source: Vec4::new(0.07, 0.052, 0.048, 3.),
        });
        for (x, y, z, size) in [
            (-6.29, 1.59, 9.62, 1.68),
            (8.12, 0.91, -2.51, 1.8),
            (-5.4, 1.52, -16.64, 1.46),
            (10., 0.8, -27., 2.),
            (-13., 0.8, -30., 3.),
        ] {
            let pos = Vec3::new(x, y, z);
            commands.spawn((
                Mesh3d(flame.clone()),
                MeshMaterial3d(fire.clone()),
                Transform::from_translation(pos).with_scale(Vec3::splat(size)),
                Aabb::from_min_max(Vec3::splat(-1.5), Vec3::splat(3.)),
                NotShadowCaster,
                ChildOf(root),
            ));
            commands.spawn((
                PointLight {
                    intensity: 112000.,
                    range: 5.,
                    color: Color::srgb_u8(255, 86, 15),
                    ..default()
                },
                Transform::from_translation(pos + Vec3::Y * 0.6),
                ChildOf(root),
            ));
            commands.spawn((
                Halo,
                Mesh3d(column.clone()),
                MeshMaterial3d(smoke.clone()),
                Transform::from_translation(pos + Vec3::Y * 6. * size)
                    .with_scale(Vec3::new(10., 12., 1.) * size),
                NotShadowCaster,
                ChildOf(root),
            ));
        }
        root
    }

    fn broadway(
        &mut self,
        commands: &mut Commands,
        assets: &AssetServer,
        loading: &mut Vec<UntypedHandle>,
    ) -> Entity {
        let sections = Landscape::load(assets, loading, "nyc/broadway.glb");
        let atlas: Handle<Image> = assets.load("nyc/atlas.png");
        let district: Handle<Image> = assets.load("nyc/district.png");
        let taxi: Handle<Mesh> = assets.load(
            GltfAssetLabel::Primitive {
                mesh: 0,
                primitive: 0,
            }
            .from_asset("nyc/taxi.glb"),
        );
        loading.extend([
            atlas.clone().untyped(),
            district.clone().untyped(),
            taxi.clone().untyped(),
        ]);
        let root = commands
            .spawn((
                Name::new("Broadway"),
                Transform::default(),
                Visibility::default(),
            ))
            .id();
        let material = self.street.add(Broadway {
            atlas,
            district,
            dial: clock_angles(0),
        });
        // Both taxis share the same small headlamp flares.
        let lens = self.meshes.add(Rectangle::new(1.65, 1.65));
        let headlamp = self.glow.add(Glow {
            source: Vec4::new(1.65, 2.05, 2.6, 0.),
        });
        let bank = sections.attach(&mut commands.entity(root), material.clone());
        commands.entity(bank).insert(HouseCull::Bank);
        // One cab per curb. Keep the street shadows in nyc/street.wesl aligned.
        for (side, z) in [(-1., -34.), (1., -15.5)] {
            for offset in [-0.58, 0.58] {
                commands.spawn((
                    Halo,
                    Mesh3d(lens.clone()),
                    MeshMaterial3d(headlamp.clone()),
                    Transform::from_xyz(side * 9.6 + offset, 0.65, z + side * 2.54),
                    NotShadowCaster,
                    ChildOf(root),
                ));
            }
            commands.spawn((
                Mesh3d(taxi.clone()),
                MeshMaterial3d(material.clone()),
                Transform::from_xyz(side * 9.6, 0., z)
                    .with_rotation(Quat::from_rotation_y(-side * FRAC_PI_2)),
                NotShadowCaster,
                ChildOf(root),
            ));
        }
        commands.spawn((
            Mesh3d(self.meshes.add(precipitation())),
            MeshMaterial3d(self.rain.add(Rain {})),
            HouseCull::Outer,
            RenderLayers::layer(1),
            NotShadowCaster,
            ChildOf(root),
        ));
        commands.insert_resource(GlobalAmbientLight {
            color: Color::srgb_u8(175, 192, 255),
            brightness: 395.,
            ..default()
        });
        commands.spawn((
            DirectionalLight {
                illuminance: 3600.,
                color: Color::srgb_u8(206, 226, 255),
                ..default()
            },
            Transform::from_xyz(-3., 7., 4.).looking_at(Vec3::ZERO, Vec3::Y),
            ChildOf(root),
        ));
        let halo = self.meshes.add(Rectangle::new(4., 4.));
        for side in [-1., 1.] {
            let tint = if side < 0. {
                Vec3::new(0.12, 0.34, 0.56)
            } else {
                Vec3::new(0.74, 0.37, 0.13)
            };
            let lamp = self.glow.add(Glow {
                source: Vec4::new(3.5, 1.75, 0.67, 0.),
            });
            let steam = self.glow.add(Glow {
                source: tint.extend(2.),
            });
            for z in [-29., -9., 11., 31.] {
                commands.spawn((
                    Halo,
                    Mesh3d(halo.clone()),
                    MeshMaterial3d(lamp.clone()),
                    Transform::from_xyz(10.7 * side, 4.4, z),
                    NotShadowCaster,
                    ChildOf(root),
                ));
                commands.spawn((
                    PointLight {
                        intensity: 38000.,
                        range: 10.,
                        radius: 1.2,
                        color: Color::linear_rgb(tint.x, tint.y, tint.z),
                        ..default()
                    },
                    Transform::from_xyz(4. * side, 2.6, z),
                    ChildOf(root),
                ));
            }
            for z in [-14., 14.] {
                commands.spawn((
                    Halo,
                    Mesh3d(halo.clone()),
                    MeshMaterial3d(steam.clone()),
                    Transform::from_xyz(6.1 * side, 1.95, z),
                    NotShadowCaster,
                    ChildOf(root),
                ));
            }
        }
        root
    }

    fn valley(
        &mut self,
        commands: &mut Commands,
        assets: &AssetServer,
        loading: &mut Vec<UntypedHandle>,
        map: Map,
    ) -> Entity {
        let dir = match map {
            Map::Kyoto => "kyoto",
            Map::Alps => "alps",
            Map::Rome => "rome",
            Map::Atlantis => "atlantis",
            Map::Eclipse => "eclipse",
            _ => unreachable!("not a two-atlas landscape"),
        };
        let sections = Landscape::load(assets, loading, &format!("{dir}/valley.glb"));
        let (atlas, district) = if map == Map::Eclipse {
            (
                repeating(assets, loading, "eclipse/atlas.png", true),
                repeating(assets, loading, "eclipse/district.png", false),
            )
        } else {
            let atlas: Handle<Image> = assets.load(format!("{dir}/atlas.png"));
            let district: Handle<Image> = assets.load(format!("{dir}/district.png"));
            loading.extend([atlas.clone().untyped(), district.clone().untyped()]);
            (atlas, district)
        };
        let mut scene =
            commands.spawn((Name::new(dir), Transform::default(), Visibility::default()));
        let (ambient, brightness, key, illuminance, sun) = match map {
            Map::Alps => {
                sections.attach(&mut scene, self.glacier.add(Glacier { atlas, district }));
                (
                    Color::srgb_u8(196, 223, 255),
                    880.,
                    Color::srgb_u8(255, 238, 208),
                    18000.,
                    ALPS_SUN,
                )
            }
            Map::Kyoto => {
                sections.attach(&mut scene, self.shrine.add(Shrine { atlas, district }));
                (
                    Color::srgb_u8(219, 189, 255),
                    435.,
                    Color::srgb_u8(255, 210, 187),
                    4800.,
                    KYOTO_MOON,
                )
            }
            Map::Rome => {
                sections.attach(
                    &mut scene,
                    self.arena.add(Arena {
                        atlas,
                        district,
                        reaction: Vec4::ZERO,
                    }),
                );
                (
                    Color::srgb_u8(248, 215, 194),
                    760.,
                    Color::srgb_u8(255, 204, 146),
                    14500.,
                    ROME_SUN,
                )
            }
            Map::Eclipse => {
                sections.attach(&mut scene, self.caldera.add(Caldera { atlas, district }));
                (
                    Color::srgb_u8(216, 217, 255),
                    925.,
                    Color::srgb_u8(255, 171, 94),
                    4100.,
                    ECLIPSE_SUN,
                )
            }
            Map::Atlantis => {
                let bank = sections.attach(&mut scene, self.ocean.add(Ocean { atlas, district }));
                scene.commands().entity(bank).insert(HouseCull::Bank);
                (
                    Color::srgb_u8(149, 215, 251),
                    620.,
                    Color::srgb_u8(183, 244, 255),
                    7300.,
                    OCEAN_LIGHT,
                )
            }
            _ => unreachable!(),
        };
        let root = scene.id();
        if matches!(map, Map::Kyoto | Map::Atlantis) {
            // Match the bank lanterns in the generators. The landscape
            // shades itself, so only the houses need lights for the rocks.
            let (bank, height, spacing, offset, tint) = if map == Map::Kyoto {
                (4.35, 1.27, 7., 0.54, Vec4::new(3.7, 1.3, 0.36, 0.))
            } else {
                (5.15, 1.15, 8., 0., Vec4::new(3.6, 2.4, 1.25, 0.))
            };
            let halo = self.meshes.add(Rectangle::new(3., 3.));
            let amber = self.glow.add(Glow { source: tint });
            for side in [-1., 1.] {
                for j in -3_i32..=3 {
                    let z = spacing * j as f32 + side * offset;
                    commands.spawn((
                        Halo,
                        Mesh3d(halo.clone()),
                        MeshMaterial3d(amber.clone()),
                        LampCenter(Vec3::new(bank * side, height, z)),
                        Transform::from_xyz(bank * side, height, z),
                        NotShadowCaster,
                        ChildOf(root),
                    ));
                    if j.abs() >= 2 {
                        commands.spawn((
                            PointLight {
                                intensity: 37000.,
                                range: 8.,
                                radius: 0.45,
                                color: Color::srgb_u8(255, 161, 75),
                                ..default()
                            },
                            Transform::from_xyz(bank * side, height, z),
                            ChildOf(root),
                        ));
                    }
                }
            }
        }
        commands.insert_resource(GlobalAmbientLight {
            color: ambient,
            brightness,
            ..default()
        });
        commands.spawn((
            DirectionalLight {
                illuminance,
                color: key,
                shadow_maps_enabled: true,
                ..default()
            },
            Transform::from_translation(sun).looking_at(Vec3::ZERO, Vec3::Y),
            CascadeShadowConfigBuilder {
                num_cascades: 1,
                maximum_distance: 45.,
                ..default()
            }
            .build(),
            ChildOf(root),
        ));
        root
    }

    pub fn spawn(
        mut self,
        commands: &mut Commands,
        assets: &AssetServer,
        map: Map,
    ) -> (Vec<UntypedHandle>, StoneLight) {
        let mut loading = Vec::new();
        let inclusions = repeating(assets, &mut loading, "lake/inclusions.png", false);
        let irradiance = match map {
            Map::Rome => repeating(assets, &mut loading, "rome/sunlight.png", true),
            Map::Atlantis => repeating(assets, &mut loading, "atlantis/caustic.png", false),
            Map::Desert => repeating(assets, &mut loading, "desert/sunlight.png", false),
            Map::Mars => repeating(assets, &mut loading, "mars/irradiance.png", false),
            _ => inclusions.clone(),
        };
        let (root, lights) = match map {
            Map::Kyoto | Map::Alps | Map::Rome | Map::Atlantis | Map::Eclipse => (
                self.valley(commands, assets, &mut loading, map),
                [Vec4::ZERO; 7],
            ),
            Map::Desert => (
                self.desert(commands, assets, &mut loading, irradiance.clone()),
                [Vec4::ZERO; 7],
            ),
            Map::Nyc => (
                self.broadway(commands, assets, &mut loading),
                [Vec4::ZERO; 7],
            ),
            Map::Lake => self.moonrise(commands, assets, &mut loading),
            Map::Mars => (
                self.ares_basin(commands, assets, &mut loading),
                [Vec4::ZERO; 7],
            ),
        };
        let atmosphere = fog(map);
        for mut camera in &mut self.camera {
            *camera = fog(map);
        }
        // The fourth component selects the sky and ice treatment.
        let sun = match map {
            Map::Desert => DESERT_SUN,
            Map::Alps => ALPS_SUN,
            Map::Rome => ROME_SUN,
            Map::Eclipse => ECLIPSE_SUN,
            Map::Atlantis => OCEAN_LIGHT,
            Map::Kyoto => KYOTO_MOON,
            _ => MARS_SUN,
        };
        let mars = sun.normalize().extend(match map {
            Map::Eclipse => -7.,
            Map::Atlantis => -6.,
            Map::Rome => -5.,
            Map::Alps => -4.,
            Map::Kyoto => -3.,
            Map::Desert => -2.,
            Map::Nyc => -1.,
            Map::Lake => 0.,
            Map::Mars => 1.,
        });
        let shadows = StoneLight(
            matches!(
                map,
                Map::Alps | Map::Mars | Map::Desert | Map::Rome | Map::Eclipse
            )
            .then(|| {
                (
                    self.meshes.add(Rectangle::new(1., 1.)),
                    self.penumbra.add(Penumbra {
                        sun: mars,
                        lightmap: irradiance.clone(),
                    }),
                )
            }),
        );
        let compact = crate::compact_rendering();
        let aspect = self.window.width() / self.window.height().max(1.);
        let reflection = self
            .images
            .add(mirror_texture(mirror_size(compact, aspect)));
        commands.spawn((
            Mirror {
                compact,
                elapsed: 0.,
                overhead: true,
            },
            Camera3d::default(),
            Camera {
                order: -1,
                ..default()
            },
            RenderTarget::Image(reflection.clone().into()),
            Tonemapping::ReinhardLuminance,
            if compact { Msaa::Off } else { Msaa::Sample4 },
            crate::perspective(),
            atmosphere,
        ));
        let mut texture = |path, srgb| repeating(assets, &mut loading, path, srgb);
        let material = self.water.add(Lake {
            irradiance,
            strokes: [EMPTY_STROKE; BRUSH_SAMPLES + 1],
            inclusions: inclusions.clone(),
            glaze: texture("lake/glaze.png", false),
            reflection,
            lines: Vec4::new(physics::SIDE, physics::TEE, physics::HOUSE, physics::HOG),
            lights,
            mars,
        });
        // Match the street opening. A full lake plane would cover the wet asphalt.
        let (width, length) = if !matches!(map, Map::Lake | Map::Mars) {
            (7., 48.)
        } else {
            (130., 130.)
        };
        let ice = self
            .meshes
            .add(Plane3d::default().mesh().size(width, length));
        commands
            .spawn_scene(bsn! { #BlackIce Mesh3d(ice) })
            .insert((
                MeshMaterial3d(material),
                RenderLayers::layer(1),
                NotShadowCaster,
                ChildOf(root),
            ));
        if map == Map::Atlantis {
            commands.insert_resource(ClearColor(Color::srgb_u8(2, 40, 63)));
            return (loading, shadows);
        }
        if map == Map::Nyc {
            commands.insert_resource(ClearColor(Color::srgb_u8(32, 32, 73)));
            return (loading, shadows);
        }
        let sky_settings = Sky {
            stars: if matches!(
                map,
                Map::Mars | Map::Desert | Map::Alps | Map::Kyoto | Map::Rome | Map::Eclipse
            ) {
                texture("mars/dust.png", false)
            } else {
                texture("lake/sky.png", true)
            },
            atmosphere: if matches!(map, Map::Desert | Map::Alps | Map::Rome | Map::Eclipse) {
                inclusions.clone()
            } else if map == Map::Kyoto {
                texture("kyoto/moon.png", false)
            } else if map == Map::Mars {
                texture("mars/earth.png", false)
            } else {
                texture("lake/aurora.png", false)
            },
            mars,
        };
        if map == Map::Mars {
            let mut glass = sky_settings.clone();
            glass.mars.w = 2.;
            commands.insert_resource(DomeGlass(self.skies.add(glass)));
        }
        if matches!(map, Map::Mars | Map::Desert) {
            let plume = self.meshes.add(Rectangle::new(13., 2.2));
            let dust = self.drift.add(Drift {
                dust: sky_settings.stars.clone(),
                sun: mars,
            });
            for side in [-1., 1.] {
                for z in [-17., -6., 6., 17.] {
                    let center = Vec3::new(5.4 * side, 0.99, z);
                    commands.spawn((
                        Mesh3d(plume.clone()),
                        MeshMaterial3d(dust.clone()),
                        Transform::from_translation(center).looking_to(Vec3::X * -side, Vec3::Y),
                        NotShadowCaster,
                        ChildOf(root),
                    ));
                }
            }
        }
        let sky_material = self.skies.add(sky_settings);
        let sky = self.meshes.add(
            Mesh::from(Cuboid::from_length(600.))
                .with_inverted_winding()
                .unwrap(),
        );
        commands.spawn((
            Mesh3d(sky),
            MeshMaterial3d(sky_material),
            NotShadowCaster,
            ChildOf(root),
        ));
        (loading, shadows)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn landscape_falls_back_when_the_camera_can_see_past_the_house() {
        use bevy::camera::{CameraProjection, ScalingMode};
        let mut camera =
            Transform::from_xyz(0., 10., -15.1).with_rotation(Quat::from_rotation_x(-FRAC_PI_2));
        let house = |w: f32, h: f32| {
            let mut lens = OrthographicProjection {
                scaling_mode: ScalingMode::AutoMin {
                    min_width: 5.2,
                    min_height: 12.8,
                },
                ..OrthographicProjection::default_3d()
            };
            lens.update(w, h);
            Projection::Orthographic(lens)
        };
        assert!(house_only(&camera, &house(1920., 1080.)));
        assert!(house_only(&camera, &house(390., 780.)));
        assert!(ice_only(&camera, &house(390., 780.)));
        assert!(!ice_only(&camera, &house(400., 780.)));
        assert!(!ice_only(&camera, &crate::perspective()));
        camera.translation.x = 0.1;
        assert!(!ice_only(&camera, &house(390., 780.)));
        camera.translation.x = 0.;
        assert!(!house_only(&camera, &house(1920., 600.)));
        assert!(!house_only(&camera, &house(300., 1200.)));
        assert!(!house_only(&camera, &crate::perspective()));
        camera.translation.z = -16.25;
        assert!(house_only(&camera, &house(1100., 780.)));
        camera.translation.x = 9.;
        assert!(!house_only(&camera, &house(1100., 780.)));
        camera.translation.x = 0.;
        camera.rotate_y(0.3);
        assert!(!house_only(&camera, &house(1100., 780.)));
    }

    #[test]
    fn avenue_clock_advances_across_shader_time_wrap() {
        let start = clock_angles(0);
        let hour = clock_angles(3600);
        assert!((hour.x - start.x - TAU / 12.).abs() < 1e-6);
        assert_eq!(start.yz(), hour.yz());
        assert_eq!(clock_angles(6600), Vec4::ZERO);
        assert_eq!(clock_angles(43200), start);
    }

    #[test]
    fn crowd_reacts_once_at_release_and_once_at_the_far_hog_line() {
        let mut fans = Crowd::default();
        let rock = |z| Some((42, z));
        assert_eq!(fans.update(None, 0.), None);
        assert_eq!(fans.update(rock(-20.), 1.), Some(0.53));
        assert_eq!(fans.update(rock(0.), 3.), None);
        assert_eq!(fans.update(rock(8.), 7.), Some(0.));
        assert_eq!(fans.update(rock(physics::HOG), 8.), Some(1.));
        assert_eq!(fans.update(rock(9.), 9.), None);
        assert_eq!(fans.update(rock(13.), 10.), None);
        assert_eq!(fans.update(None, 11.), None);
        assert_eq!(fans.update(rock(-20.), 12.), Some(0.53));
    }

    #[test]
    fn webgl_tree_lods_switch_without_dither_or_gaps() {
        let [near, far] = tree_ranges(true, false);
        assert!(near.is_abrupt() && far.is_abrupt());
        for distance in [0., 17., 29.99, 30., 30.01, 80.] {
            assert_eq!(near.is_visible_at_all(distance), distance < 30.);
            assert_eq!(far.is_visible_at_all(distance), distance >= 30.);
        }
    }

    #[test]
    fn mirror_covers_portrait_through_super_ultrawide_within_budget() {
        for i in 40..=480 {
            let aspect = i as f32 / 100.;
            let size = mirror_size(true, aspect);
            assert!(size.x as f32 / size.y as f32 > aspect + 0.04);
            assert!(size.element_product() <= 84_000);
            assert_eq!(mirror_size(false, aspect), size * 2);
        }
    }

    #[test]
    fn compact_mirror_follows_motion_and_resumes_after_overhead() {
        let mut m = Mirror {
            compact: true,
            elapsed: 0.,
            overhead: true,
        };
        let dt = 1. / 120.;
        assert!(m.refresh(true, false, dt));
        assert_eq!((0..120).filter(|_| m.refresh(true, false, dt)).count(), 30);
        assert!(m.refresh(true, true, dt));
        assert!(!m.refresh(false, true, dt));
        assert!(m.refresh(true, false, dt));
        assert!(m.refresh(true, false, 1. / 24.));
        m.compact = false;
        assert!(m.refresh(true, false, dt));
    }

    #[test]
    fn compact_tree_ranges_meet_at_nineteen_metres() {
        let [near, far] = tree_ranges(true, true);
        for d in [18.99, 19., 19.01] {
            assert_eq!(near.is_visible_at_all(d), d < 19.);
            assert_eq!(far.is_visible_at_all(d), d >= 19.);
        }
    }

    #[test]
    fn tree_lods_are_shared_by_both_views() {
        let mut app = App::new();
        app.add_systems(Update, configure_scenery);
        let [near, far, background] = [Scenery::NearTree, Scenery::FarTree, Scenery::Background]
            .map(|kind| {
                let root = app.world_mut().spawn(kind).id();
                let node = app.world_mut().spawn(ChildOf(root)).id();
                app.world_mut()
                    .spawn((Mesh3d::default(), ChildOf(node)))
                    .id()
            });
        app.update();
        let world = app.world();
        let visible = |entity: Entity, camera: RenderLayers, distance| {
            let mesh = world.entity(entity);
            let layers = mesh.get::<RenderLayers>().cloned().unwrap_or_default();
            layers.intersects(&camera)
                && mesh
                    .get::<VisibilityRange>()
                    .is_none_or(|range| range.is_visible_at_all(distance))
        };
        for (distance, high, low) in [
            (10., true, false),
            (25., true, false),
            (30., !cfg!(target_arch = "wasm32"), true),
            (40., false, true),
        ] {
            for camera in [view_layers(), RenderLayers::default()] {
                assert_eq!(visible(near, camera.clone(), distance), high);
                assert_eq!(visible(far, camera.clone(), distance), low);
                assert!(visible(background, camera, distance));
            }
        }
        for id in [near, far, background] {
            assert!(world.entity(id).contains::<NotShadowCaster>());
        }
    }
}
