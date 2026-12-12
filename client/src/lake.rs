use crate::{MainView, map::Map, physics};
use bevy::{
    asset::{RenderAssetUsages, uuid_handle},
    camera::{
        RenderTarget,
        primitives::Aabb,
        visibility::{RenderLayers, VisibilityRange},
    },
    core_pipeline::tonemapping::Tonemapping,
    ecs::system::SystemParam,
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

#[derive(Asset, TypePath, AsBindGroup, Debug, Clone)]
struct Broadway {
    #[texture(0)]
    #[sampler(1)]
    atlas: Handle<Image>,
    #[texture(2)]
    district: Handle<Image>,
}

impl Material for Broadway {
    fn fragment_shader() -> ShaderRef {
        "nyc/street.wesl".into()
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
            MaterialPlugin::<Broadway>::default(),
            MaterialPlugin::<Drift>::default(),
            MaterialPlugin::<Lake>::default(),
            MaterialPlugin::<Sky>::default(),
            MaterialPlugin::<Flurries>::default(),
            MaterialPlugin::<Campfire>::default(),
            MaterialPlugin::<Glow>::default(),
        ))
        .insert_resource(DirectionalLightShadowMap { size: 1024 })
        .add_systems(
            Update,
            (
                firelight,
                configure_scenery,
                glaze_domes.run_if(resource_exists::<DomeGlass>),
            ),
        )
        .add_systems(
            PostUpdate,
            mirror
                .after(crate::draw)
                .before(TransformSystems::Propagate),
        );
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

fn snowfall() -> Mesh {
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
struct Mirror;

#[derive(Component)]
struct Hearth;

#[derive(Component)]
struct Halo;

pub fn view_layers() -> RenderLayers {
    RenderLayers::layer(0).with(1)
}

// One direction for the sun disc, the shadow map and the highlight on the ice.
const MARS_SUN: Vec3 = Vec3::new(-0.79, 0.35, -1.);

const DESERT_SUN: Vec3 = Vec3::new(0.34, 0.38, -1.);
pub fn fog(map: Map) -> DistanceFog {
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

type ReflectionView = (With<Mirror>, Without<MainView>);
type LightSprite = (With<Halo>, Without<MainView>, Without<Mirror>);

fn mirror(
    main: Single<(&Transform, &Projection), With<MainView>>,
    mut mirrors: Query<(&mut Transform, &mut Projection, &mut Camera), ReflectionView>,
    mut halos: Query<&mut Transform, LightSprite>,
) {
    let (eye, projection) = *main;
    for (mut pose, mut lens, mut camera) in &mut mirrors {
        camera.is_active = matches!(projection, Projection::Perspective(_));
        if let Projection::Perspective(main_lens) = projection {
            let flip = Vec3::new(1., -1., 1.);
            *pose = Transform::from_translation(eye.translation * flip)
                .looking_to(*eye.forward() * flip, -*eye.up() * flip);
            if let Projection::Perspective(ref mut reflected) = *lens {
                reflected.fov = main_lens.fov;
            }
        }
    }
    for mut pose in &mut halos {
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
    meshes: ResMut<'w, Assets<Mesh>>,
    camera: Query<'w, 's, &'static mut DistanceFog, With<MainView>>,
    images: ResMut<'w, Assets<Image>>,
    water: ResMut<'w, Assets<Lake>>,
    skies: ResMut<'w, Assets<Sky>>,
    surfaces: ResMut<'w, Assets<StandardMaterial>>,
    street: ResMut<'w, Assets<Broadway>>,
    drift: ResMut<'w, Assets<Drift>>,
    flurries: ResMut<'w, Assets<Flurries>>,
    glow: ResMut<'w, Assets<Glow>>,
    fire: ResMut<'w, Assets<Campfire>>,
}

fn prop(handle: Handle<WorldAsset>, at: Vec3, angle: f32, size: f32) -> impl Scene {
    bsn! {
        WorldAssetRoot(handle)
        Transform { translation: at, rotation: Quat::from_rotation_y(angle), scale: Vec3::splat(size) }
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

fn tree_ranges(webgl: bool) -> [VisibilityRange; 2] {
    // Bevy 0.20.1's dither shader expects a 1024-byte uniform at binding 14
    // on WebGL2, but the pipeline declares 16 bytes. Abrupt ranges use CPU culling only.
    let transition = if webgl { 30.0..30.0 } else { 27.0..33.0 };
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
        let [near, far] = tree_ranges(cfg!(target_arch = "wasm32"));
        match kind {
            Scenery::NearTree => {
                mesh.insert(near);
            }
            Scenery::FarTree => {
                mesh.insert(far);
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
            Mesh3d(self.meshes.add(snowfall())),
            MeshMaterial3d(self.flurries.add(Flurries {})),
            RenderLayers::layer(1),
            NotShadowCaster,
            ChildOf(root),
        ));
        let fixture = load("spotlight");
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
            source: Vec4::new(0.65, 0.29, 0.071, 0.),
        });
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
            color: Color::srgb_u8(145, 182, 255),
            brightness: 278.,
            ..default()
        });
        commands.spawn((
            DirectionalLight {
                illuminance: 3080.,
                color: Color::srgb_u8(157, 194, 255),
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
    ) -> Entity {
        let mesh: Handle<Mesh> = assets.load(
            GltfAssetLabel::Primitive {
                mesh: 0,
                primitive: 0,
            }
            .from_asset("desert/quarter.glb"),
        );
        let surface_texture = |path: &'static str, srgb: bool| -> Handle<Image> {
            assets
                .load_builder()
                .with_settings(move |s: &mut ImageLoaderSettings| {
                    s.is_srgb = srgb;
                    s.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
                        address_mode_u: ImageAddressMode::Repeat,
                        address_mode_v: ImageAddressMode::Repeat,
                        ..ImageSamplerDescriptor::linear()
                    });
                })
                .load(path)
        };
        let grit = surface_texture("desert/grit.png", true);
        let relief = surface_texture("desert/relief.png", false);
        loading.extend([
            mesh.clone().untyped(),
            grit.clone().untyped(),
            relief.clone().untyped(),
        ]);
        let root = commands
            .spawn((
                Name::new("Desert"),
                Transform::default(),
                Visibility::default(),
            ))
            .id();
        commands.spawn((
            Mesh3d(mesh),
            MeshMaterial3d(self.surfaces.add(StandardMaterial {
                base_color_texture: Some(grit),
                normal_map_texture: Some(relief),
                perceptual_roughness: 0.88,
                ..default()
            })),
            ChildOf(root),
        ));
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
        let mesh: Handle<Mesh> = assets.load(
            GltfAssetLabel::Primitive {
                mesh: 0,
                primitive: 0,
            }
            .from_asset("nyc/broadway.glb"),
        );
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
            mesh.clone().untyped(),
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
        let material = self.street.add(Broadway { atlas, district });
        commands.spawn((
            Mesh3d(mesh),
            MeshMaterial3d(material.clone()),
            NotShadowCaster,
            ChildOf(root),
        ));
        for side in [-1., 1.] {
            for z in [-17., 4., 32.] {
                commands.spawn((
                    Mesh3d(taxi.clone()),
                    MeshMaterial3d(material.clone()),
                    Transform::from_xyz(side * 9.6, 0., z + side * 1.5)
                        .with_rotation(Quat::from_rotation_y(-side * FRAC_PI_2)),
                    NotShadowCaster,
                    ChildOf(root),
                ));
            }
            for x in [-7.4, 7.4] {
                commands.spawn((
                    Mesh3d(taxi.clone()),
                    MeshMaterial3d(material.clone()),
                    Transform::from_xyz(x, 0., side * 43.)
                        .with_rotation(Quat::from_rotation_y(if side > 0. { PI } else { 0. })),
                    NotShadowCaster,
                    ChildOf(root),
                ));
            }
        }
        commands.spawn((
            Mesh3d(self.meshes.add(snowfall())),
            MeshMaterial3d(self.flurries.add(Flurries {})),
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
                Vec3::new(0.13, 0.66, 1.)
            } else {
                Vec3::new(1., 0.08, 0.32)
            };
            let lamp = self.glow.add(Glow {
                source: Vec4::new(1.6, 1.05, 0.56, 0.),
            });
            let steam = self.glow.add(Glow {
                source: tint.extend(2.),
            });
            for z in [-21., -7., 7., 21.] {
                commands.spawn((
                    Halo,
                    Mesh3d(halo.clone()),
                    MeshMaterial3d(lamp.clone()),
                    Transform::from_xyz(6.5 * side, 4.4, z),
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

    pub fn spawn(
        mut self,
        commands: &mut Commands,
        assets: &AssetServer,
        map: Map,
    ) -> Vec<UntypedHandle> {
        let mut loading = Vec::new();
        let (root, lights) = match map {
            Map::Desert => (self.desert(commands, assets, &mut loading), [Vec4::ZERO; 7]),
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
        let sun = if map == Map::Desert {
            DESERT_SUN
        } else {
            MARS_SUN
        };
        let mars = sun.normalize().extend(match map {
            Map::Desert => -2.,
            Map::Nyc => -1.,
            Map::Lake => 0.,
            Map::Mars => 1.,
        });
        let compact = crate::compact_rendering();
        let reflection = self.images.add(Image::new_target_texture(
            if compact { 384 } else { 768 },
            if compact { 216 } else { 432 },
            TextureFormat::Rgba8UnormSrgb,
            None,
        ));
        commands.spawn((
            Mirror,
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
        let mut texture = |path: &'static str, srgb: bool| {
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
        };
        let inclusions = texture("lake/inclusions.png", false);
        let material = self.water.add(Lake {
            irradiance: if map == Map::Mars {
                texture("mars/irradiance.png", false)
            } else {
                inclusions.clone()
            },
            inclusions: inclusions.clone(),
            glaze: texture("lake/glaze.png", false),
            reflection,
            lines: Vec4::new(physics::SIDE, physics::TEE, physics::HOUSE, physics::HOG),
            lights,
            mars,
        });
        // Match the street opening. A full lake plane would cover the wet asphalt.
        let (width, length) = if matches!(map, Map::Nyc | Map::Desert) {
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
        if map == Map::Nyc {
            commands.insert_resource(ClearColor(Color::srgb_u8(32, 32, 73)));
            return loading;
        }
        let sky_settings = Sky {
            stars: if matches!(map, Map::Mars | Map::Desert) {
                texture("mars/dust.png", false)
            } else {
                texture("lake/sky.png", true)
            },
            atmosphere: if map == Map::Desert {
                inclusions.clone()
            } else if map == Map::Mars {
                texture("mars/earth.png", true)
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
        loading
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn webgl_tree_lods_switch_without_dither_or_gaps() {
        let [near, far] = tree_ranges(true);
        assert!(near.is_abrupt() && far.is_abrupt());
        for distance in [0., 17., 29.99, 30., 30.01, 80.] {
            assert_eq!(near.is_visible_at_all(distance), distance < 30.);
            assert_eq!(far.is_visible_at_all(distance), distance >= 30.);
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
