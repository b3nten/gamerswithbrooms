use bevy::{
    core_pipeline::tonemapping::Tonemapping, prelude::*, render::render_resource::TextureFormat,
};
use wasm_bindgen::prelude::*;

mod input;
mod lake;
#[path = "../../map.rs"]
mod map;
mod network;
#[path = "../../physics.rs"]
mod physics;
#[cfg(not(target_arch = "wasm32"))]
pub mod preview;
mod stone_detail;
mod ui;
pub use network::*;

impl map::Map {
    pub const VENUES: [(Self, &'static str); 9] = [
        (Self::Lake, "Lake"),
        (Self::Mars, "Mars"),
        (Self::Nyc, "NYC"),
        (Self::Desert, "Desert"),
        (Self::Kyoto, "Kyoto"),
        (Self::Alps, "Alps"),
        (Self::Rome, "Rome"),
        (Self::Atlantis, "Atlantis"),
        (Self::Eclipse, "Eclipse"),
    ];
}

#[derive(Resource)]
pub struct Frame(pub [f32; FRAME_SIZE]);

#[derive(Resource)]
struct Models {
    handles: Vec<UntypedHandle>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum RinkLoad {
    Loading(usize, usize),
    Failed,
    Ready,
}

impl Models {
    // Count top-level assets once their entire dependency trees are ready.
    // A failed embedded texture must surface just like a failed model.
    fn progress(&self, assets: &AssetServer) -> RinkLoad {
        let mut completed = 0;
        for handle in &self.handles {
            let Some((asset, deps, recursive)) = assets.get_load_states(handle.id()) else {
                continue;
            };
            if asset.is_failed() || deps.is_failed() || recursive.is_failed() {
                return RinkLoad::Failed;
            }
            if asset.is_loaded() && deps.is_loaded() && recursive.is_loaded() {
                completed += 1;
            }
        }
        if completed == self.handles.len() {
            RinkLoad::Ready
        } else {
            RinkLoad::Loading(completed, self.handles.len())
        }
    }
}

#[derive(Component)]
struct Piece(usize);

#[derive(Component)]
struct MainView;

#[derive(Component)]
struct BroomShadow;

#[derive(Default)]
struct Finishes {
    handles: [Option<Handle<StandardMaterial>>; 2],
    lacquer: Option<Handle<StandardMaterial>>,
}

const TEAM_COLORS: [Color; 2] = [Color::srgb_u8(240, 24, 42), Color::srgb_u8(18, 95, 245)];
const AIM_EMISSION: [LinearRgba; 2] = [
    LinearRgba::rgb(1.6, 0.085, 0.045),
    LinearRgba::rgb(0.035, 0.58, 1.6),
];
const BROOM: usize = physics::ROCKS_PER_COLOR * 2;
const FRAME_SIZE: usize = 4 + (BROOM + 1) * 4;

#[wasm_bindgen(start)]
pub fn run() {
    App::new()
        .add_plugins(
            DefaultPlugins
                .set(AssetPlugin {
                    meta_check: bevy::asset::AssetMetaCheck::Never,
                    ..default()
                })
                .set(WindowPlugin {
                    primary_window: Some(Window {
                        canvas: Some("#rink".into()),
                        fit_canvas_to_parent: true,
                        ..default()
                    }),
                    ..default()
                }),
        )
        .add_plugins((ui::UiPlugin, input::InputPlugin, lake::LakePlugin))
        .init_resource::<Session>()
        .insert_resource(Frame([0.; FRAME_SIZE]))
        .add_systems(Startup, camera)
        .add_systems(PreUpdate, network::network)
        .add_systems(Last, filter_textures)
        .add_systems(
            Update,
            (
                setup.run_if(not(resource_exists::<Models>)),
                finish_equipment,
                stone_detail::register.run_if(resource_exists::<stone_detail::DistantRock>),
                broom_shadow,
            ),
        )
        .add_systems(
            PostUpdate,
            (draw, stone_detail::update)
                .chain()
                .run_if(resource_exists::<Models>)
                .before(TransformSystems::Propagate),
        )
        .run();
}

fn setup(
    mut commands: Commands,
    assets: Res<AssetServer>,
    session: Res<Session>,
    lake: lake::LakeAssets,
) {
    let Some(state) = &session.state else { return };
    let (mut handles, shadows) = lake.spawn(&mut commands, &assets, state.map);
    let [rock, broom] = ["rock.glb", "broom.glb"]
        .map(|name| assets.load(GltfAssetLabel::Scene(0).from_asset(name)));
    for index in 0..=BROOM {
        let handle = if index == BROOM { &broom } else { &rock };
        let piece = commands
            .spawn((
                WorldAssetRoot(handle.clone()),
                Piece(index),
                Visibility::Hidden,
            ))
            .id();
        if index != BROOM {
            shadows.attach(&mut commands, piece);
        }
    }
    handles.extend([rock.untyped(), broom.untyped()]);
    commands.insert_resource(stone_detail::load(&assets, &mut handles));
    commands.insert_resource(Models { handles });
}

const BASE_FOV: f32 = 1.2;

fn perspective() -> Projection {
    Projection::Perspective(PerspectiveProjection {
        fov: BASE_FOV,
        near: 0.42,
        ..default()
    })
}

// High-density touch displays already render several pixels per CSS pixel.
fn compact_rendering() -> bool {
    #[cfg(target_arch = "wasm32")]
    return web_sys::window()
        .is_some_and(|w| w.navigator().max_touch_points() > 0 && w.device_pixel_ratio() >= 2.);
    #[cfg(not(target_arch = "wasm32"))]
    false
}

fn camera(mut commands: Commands) {
    commands.spawn((
        Camera3d::default(),
        MainView,
        IsDefaultUiCamera,
        lake::view_layers(),
        lake::fog(map::Map::Lake),
        Tonemapping::ReinhardLuminance,
        if compact_rendering() {
            Msaa::Off
        } else {
            Msaa::Sample4
        },
        perspective(),
    ));
}

fn filter_textures(
    mut events: MessageReader<AssetEvent<Image>>,
    server: Res<AssetServer>,
    mut images: ResMut<Assets<Image>>,
) {
    for event in events.read() {
        if let AssetEvent::Added { id } = event
            && let Some(path) = server.get_path(*id)
            && matches!(path.get_extension(), Some("glb" | "png"))
            && let Some(image) = images.get_mut_untracked(*id)
        {
            // Distant shore props are much smaller on screen than the
            // trees, playing equipment, ice or full-screen sky.
            let prop = path.path().starts_with("lake")
                && matches!(
                    path.path().file_stem().and_then(|s| s.to_str()),
                    Some(
                        "cabin"
                            | "bench"
                            | "flask"
                            | "skis"
                            | "logs"
                            | "sled"
                            | "treeline"
                            | "firepit"
                            | "spotlight"
                    )
                );
            let reduce = compact_rendering() && (prop || image.width().max(image.height()) > 1024);
            mipmaps(image, reduce);
        }
    }
}

fn mipmaps(image: &mut Image, downsample: bool) {
    let descriptor = &mut image.texture_descriptor;
    if descriptor.mip_level_count != 1
        || descriptor.size.depth_or_array_layers != 1
        || !matches!(
            descriptor.format,
            TextureFormat::Rgba8Unorm | TextureFormat::Rgba8UnormSrgb
        )
    {
        return;
    }
    let Some(data) = &mut image.data else { return };
    let mut width = descriptor.size.width as usize;
    let mut height = descriptor.size.height as usize;
    let mut start = 0;
    // Static textures only need their pixels until Bevy uploads them.
    image.asset_usage = bevy::asset::RenderAssetUsages::RENDER_WORLD;
    let mut reduce = downsample && width.max(height) > 256;
    if !reduce {
        data.reserve_exact(data.len() / 3);
    }
    while width > 1 || height > 1 {
        // Write the first reduced level over the source. Each 2x2 block
        // is read before its pixels can be overwritten.
        let next = if reduce { 0 } else { data.len() };
        let stride = width * 4;
        let across = if width > 1 { 4 } else { 0 };
        let down = if height > 1 { stride } else { 0 };
        width = (width / 2).max(1);
        height = (height / 2).max(1);
        let end = next + width * height * 4;
        if !reduce {
            data.resize(end, 0);
        }
        let mut output = next;
        for row in 0..height {
            for column in 0..width {
                let pixel = start + 2 * row * stride + 8 * column;
                for channel in pixel..pixel + 4 {
                    let sum = u16::from(data[channel])
                        + u16::from(data[channel + across])
                        + u16::from(data[channel + down])
                        + u16::from(data[channel + across + down]);
                    data[output] = ((sum + 2) / 4) as u8;
                    output += 1;
                }
            }
        }
        start = next;
        if reduce {
            descriptor.size.width = width as u32;
            descriptor.size.height = height as u32;
            data.truncate(end);
            reduce = false;
        } else {
            descriptor.mip_level_count += 1;
        }
    }
    image
        .sampler
        .get_or_init_descriptor()
        .set_anisotropic_filter(4);
}

fn finish_equipment(
    mut commands: Commands,
    session: Res<Session>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut meshes: Query<
        (
            Entity,
            &bevy::gltf::GltfMaterialName,
            &mut MeshMaterial3d<StandardMaterial>,
        ),
        Added<bevy::gltf::GltfMaterialName>,
    >,
    parents: Query<&ChildOf>,
    pieces: Query<&Piece>,
    mut finishes: Local<Finishes>,
) {
    for (entity, name, mut material) in &mut meshes {
        if !matches!(name.0.as_str(), "Handle" | "Lacquer" | "Contact") {
            continue;
        }
        let Some(piece) = parents
            .iter_ancestors(entity)
            .find_map(|ancestor| pieces.get(ancestor).ok())
        else {
            continue;
        };
        if piece.0 == BROOM {
            if name.0 == "Contact" {
                commands
                    .entity(entity)
                    .insert((BroomShadow, Visibility::Hidden));
            } else if name.0 == "Lacquer" {
                finishes.lacquer = Some(material.0.clone());
            }
        } else if name.0 == "Handle" {
            let team = piece.0 / physics::ROCKS_PER_COLOR;
            let tinted = finishes.handles[team].get_or_insert_with(|| {
                let mut finish = materials.get(&material.0).cloned().unwrap_or_default();
                finish.base_color = TEAM_COLORS[team];
                materials.add(finish)
            });
            material.0 = tinted.clone();
        }
    }
    if let (Some(handle), Some(state)) = (&finishes.lacquer, &session.state)
        && let Some(mut finish) = materials.get_mut(handle)
    {
        let team = state.game.turn;
        let emission = if session.shot && !state.game.moving {
            AIM_EMISSION[team]
        } else {
            LinearRgba::BLACK
        };
        if finish.base_color != TEAM_COLORS[team] || finish.emissive != emission {
            finish.base_color = TEAM_COLORS[team];
            finish.emissive = emission;
        }
    }
}

fn broom_shadow(session: Res<Session>, mut shadow: Query<&mut Visibility, With<BroomShadow>>) {
    let visible = session
        .state
        .as_ref()
        .is_some_and(|state| state.game.moving);
    for mut visibility in &mut shadow {
        visibility.set_if_neq(if visible {
            Visibility::Inherited
        } else {
            Visibility::Hidden
        });
    }
}

fn stand_broom(transform: &mut Transform) {
    transform.rotation = Quat::from_rotation_y(-std::f32::consts::FRAC_PI_2)
        * Quat::from_rotation_z(84_f32.to_radians());
    let tip = Vec3::new(-0.135, 0.008, 0.);
    transform.translation -= transform.rotation * (transform.scale * tip);
}

fn draw(
    models: Res<Models>,
    mut session: ResMut<Session>,
    frame: Res<Frame>,
    assets: Res<AssetServer>,
    mut camera: Single<&mut Transform, With<MainView>>,
    mut pieces: Query<(&Piece, &mut Transform, &mut Visibility), Without<MainView>>,
) {
    if !session.loaded() {
        let next = models.progress(&assets);
        if next != session.rink {
            session.rink = next;
            if session.loaded() {
                send(serde_json::json!({"type":"ready"}));
            }
        }
    }
    let frame = frame.0;
    camera.translation = Vec3::from_slice(&frame);
    camera.rotation = Quat::from_rotation_x(-frame[3]);
    let sweeping = session
        .state
        .as_ref()
        .is_some_and(|state| state.game.moving);
    for (piece, mut transform, mut visibility) in &mut pieces {
        let offset = 4 + piece.0 * 4;
        let scale = frame[offset + 3];
        if scale == 0. {
            *visibility = Visibility::Hidden;
            continue;
        }
        *visibility = Visibility::Inherited;
        transform.translation = Vec3::new(frame[offset], 0.001, -frame[offset + 1]);
        // The grip in tools/equipment.py points 29 degrees above the model's X axis.
        // Align its fixed end with the sheet at zero spin.
        let alignment = if piece.0 == BROOM {
            0.
        } else {
            (90_f32 + 29.).to_radians()
        };
        transform.rotation = Quat::from_rotation_y(-alignment - frame[offset + 2]);
        transform.scale = Vec3::splat(scale);
        if piece.0 == BROOM && !sweeping {
            stand_broom(&mut transform);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use bevy::render::render_resource::{Extent3d, TextureDimension};

    #[test]
    fn picker_names_match_wire_values_and_previews() {
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets/venues");
        for (index, (map, name)) in map::Map::VENUES.into_iter().enumerate() {
            let key = name.to_ascii_lowercase();
            assert_eq!(serde_json::to_value(map).unwrap(), key);
            assert!(
                assets.join(format!("{key}.png")).is_file(),
                "Missing {name} preview"
            );
            assert!(
                !map::Map::VENUES[..index]
                    .iter()
                    .any(|(other, _)| *other == map)
            );
        }
    }

    #[test]
    fn compact_texture_matches_full_chain_without_largest_level() {
        let size = Extent3d {
            width: 2048,
            height: 16,
            depth_or_array_layers: 1,
        };
        let len = (size.width * size.height * 4) as usize;
        let mut full = Image::new(
            size,
            TextureDimension::D2,
            (0..len).map(|i| (i % 251) as u8).collect(),
            TextureFormat::Rgba8UnormSrgb,
            default(),
        );
        let mut compact = full.clone();
        mipmaps(&mut full, false);
        mipmaps(&mut compact, true);
        assert_eq!(compact.size(), UVec2::new(1024, 8));
        assert_eq!(compact.texture_descriptor.mip_level_count, 11);
        assert_eq!(compact.data.unwrap(), full.data.unwrap()[len..]);
    }
}
