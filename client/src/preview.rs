use crate::{MainView, Piece, camera, filter_textures, finish_equipment, lake, network::Session};
use bevy::{
    camera::RenderTarget,
    prelude::*,
    render::render_resource::TextureFormat,
    render::view::screenshot::{Screenshot, ScreenshotCaptured, save_to_disk},
};

#[derive(Resource)]
struct Capture {
    waiting: Vec<UntypedHandle>,
    frame: usize,
    retries: u8,
    angle: usize,
    output: Option<String>,
    target: Option<Handle<Image>>,
}

const SHOT: [f32; 4] = crate::input::SHOT;
const VIEWS: [(&str, Vec3, Vec3, f32); 18] = [
    (
        "lake",
        Vec3::new(-2.45, 1.35, -8.45),
        Vec3::new(2.06, 1.13, -17.),
        0.88,
    ),
    (
        "shot",
        Vec3::new(SHOT[0], SHOT[1], SHOT[2]),
        Vec3::NEG_Z,
        1.2,
    ),
    (
        "fire",
        Vec3::new(2.6, 1.58, -11.05),
        Vec3::new(5.53, 0.92, -13.78),
        0.91,
    ),
    (
        "house",
        Vec3::new(0., 10., -15.1),
        Vec3::new(0., 0., -15.1),
        1.2,
    ),
    (
        "ice",
        Vec3::new(0.9, 0.39, -15.65),
        Vec3::new(0., 0.14, -17.62),
        0.68,
    ),
    (
        "cabin",
        Vec3::new(-3., 1.58, -0.48),
        Vec3::new(-10.9, 3.65, -11.6),
        0.85,
    ),
    (
        "valley",
        Vec3::new(1.4, 1.42, 4.28),
        Vec3::new(-1.68, 2.94, -16.2),
        1.07,
    ),
    (
        "taxi",
        Vec3::new(5.6, 1.13, -11.56),
        Vec3::new(9.6, 0.97, -15.5),
        0.64,
    ),
    (
        "wreck",
        Vec3::new(-0.55, 1.45, 14.2),
        Vec3::new(-6.4, 1.5, 9.),
        0.83,
    ),
    (
        "crash",
        Vec3::new(0., 1.34, 0.22),
        Vec3::new(6., 1.55, -5.),
        0.9,
    ),
    (
        "rubble",
        Vec3::new(2.21, 1.19, 12.14),
        Vec3::new(5.2, 0.49, 9.24),
        0.78,
    ),
    (
        "manta",
        Vec3::new(5.2, 1.41, -1.9),
        Vec3::new(2.4, 13.4, -5.),
        1.08,
    ),
    (
        "orbit",
        Vec3::new(0., 6.4, -18.),
        Vec3::new(0.73, 7.87, -28.),
        0.215,
    ),
    (
        "gondola",
        Vec3::new(2.8, 12.2, -20.),
        Vec3::new(0., 16.8, -30.),
        0.54,
    ),
    (
        "express",
        Vec3::new(38., 13.65, -41.),
        Vec3::new(26., 12.64, -56.),
        0.57,
    ),
    (
        "clock",
        Vec3::new(-8.8, 18.2, -67.),
        Vec3::new(0., 27.4, -93.),
        0.78,
    ),
    (
        "arena",
        Vec3::new(9., 13.2, 24.),
        Vec3::new(-3., 7.9, -8.),
        1.12,
    ),
    (
        "cranes",
        Vec3::new(0., 0.76, 22.42),
        Vec3::new(14., 18.4, -54.),
        0.228,
    ),
];

pub fn run() {
    App::new()
        .add_plugins(
            DefaultPlugins
                .set(bevy::render::RenderPlugin {
                    synchronous_pipeline_compilation: true,
                    ..default()
                })
                .set(AssetPlugin {
                    file_path: concat!(env!("CARGO_MANIFEST_DIR"), "/../assets").into(),
                    ..default()
                })
                .set(WindowPlugin {
                    primary_window: Some(Window {
                        title: "Curling | 1–9, 0, R, M, O, G, E, T, A, C views · Space capture"
                            .into(),
                        resolution: (1600, 900).into(),
                        ..default()
                    }),
                    ..default()
                }),
        )
        .add_plugins(lake::LakePlugin)
        .init_resource::<Session>()
        .add_systems(Startup, (camera, setup, prepare_capture).chain())
        .add_systems(Last, filter_textures)
        .add_systems(Update, (finish_equipment, capture))
        .run();
}

fn setup(
    mut commands: Commands,
    assets: Res<AssetServer>,
    lake: lake::LakeAssets,
    mut time: ResMut<Time<Virtual>>,
) {
    let mut args = std::env::args().skip(1).peekable();
    let map = crate::map::Map::VENUES
        .into_iter()
        .skip(1) // The legacy "lake" argument selects a camera angle.
        .find(|(_, name)| args.next_if(|arg| arg.eq_ignore_ascii_case(name)).is_some())
        .map(|(map, _)| map)
        .unwrap_or_default();
    let (mut waiting, shadows) = lake.spawn(&mut commands, &assets, map);
    let rock: Handle<WorldAsset> = assets.load(GltfAssetLabel::Scene(0).from_asset("rock.glb"));
    for (index, across, along) in [
        (0, 0., 20.8),
        (1, -0.32, -17.41),
        (8, 0.23, -17.12),
        (9, -0.85, -16.4),
    ] {
        let piece = commands
            .spawn((
                WorldAssetRoot(rock.clone()),
                Piece(index),
                Transform::from_xyz(across, 0.001, along),
            ))
            .id();
        shadows.attach(&mut commands, piece);
    }
    waiting.push(rock.untyped());
    let view = args.next().unwrap_or_else(|| "lake".into());
    let output = args.next();
    // A fixed clock lets artists compare the same phase of long sky and
    // vehicle animations without depending on asset loading speed.
    if let Some(seconds) = args.next() {
        let seconds: f64 = seconds.parse().expect("Preview time in seconds");
        time.pause();
        time.advance_by(std::time::Duration::from_secs_f64(seconds));
        time.advance_by(std::time::Duration::ZERO);
    }
    commands.insert_resource(Capture {
        waiting,
        frame: 0,
        retries: 0,
        angle: VIEWS.iter().position(|entry| entry.0 == view).expect(
            "Use lake, shot, fire, house, ice, cabin, valley, taxi, wreck, crash, rubble, manta, orbit, gondola, express, clock, arena or cranes",
        ),
        output,
        target: None,
    });
}

// A window surface can be black when occluded or when the display sleeps.
// File exports use a fixed 16:9 target independent of desktop scaling.
fn prepare_capture(
    mut state: ResMut<Capture>,
    mut images: ResMut<Assets<Image>>,
    mut commands: Commands,
    camera: Single<Entity, With<MainView>>,
) {
    if state.output.is_some() {
        let image = images.add(Image::new_target_texture(
            3200,
            1800,
            TextureFormat::Rgba8UnormSrgb,
            None,
        ));
        commands.entity(*camera).insert((
            RenderTarget::Image(image.clone().into()),
            bevy::camera::ShadowLodOrigin,
        ));
        state.target = Some(image);
    }
}

fn capture(
    mut commands: Commands,
    keys: Res<ButtonInput<KeyCode>>,
    assets: Res<AssetServer>,
    mut capture: ResMut<Capture>,
    mut camera: Single<(&mut Transform, &mut Projection), With<MainView>>,
) {
    for (angle, key) in [
        KeyCode::Digit1,
        KeyCode::Digit2,
        KeyCode::Digit3,
        KeyCode::Digit4,
        KeyCode::Digit5,
        KeyCode::Digit6,
        KeyCode::Digit7,
        KeyCode::Digit8,
        KeyCode::Digit9,
        KeyCode::Digit0,
        KeyCode::KeyR,
        KeyCode::KeyM,
        KeyCode::KeyO,
        KeyCode::KeyG,
        KeyCode::KeyE,
        KeyCode::KeyT,
        KeyCode::KeyA,
        KeyCode::KeyC,
    ]
    .into_iter()
    .enumerate()
    {
        if keys.just_pressed(key) {
            capture.angle = angle;
            capture.frame = 0;
        }
    }
    let (name, eye, target, fov) = VIEWS[capture.angle];
    if capture.frame == 0 {
        let overhead = name == "house";
        *camera.0 = if name == "shot" {
            Transform::from_translation(eye).with_rotation(Quat::from_rotation_x(-SHOT[3]))
        } else {
            Transform::from_translation(eye)
                .looking_at(target, if overhead { Vec3::NEG_Z } else { Vec3::Y })
        };
        *camera.1 = if overhead {
            Projection::Orthographic(OrthographicProjection {
                scaling_mode: bevy::camera::ScalingMode::AutoMin {
                    min_width: 5.2,
                    min_height: 12.8,
                },
                ..OrthographicProjection::default_3d()
            })
        } else if name == "shot" {
            crate::perspective()
        } else {
            Projection::Perspective(PerspectiveProjection {
                fov,
                near: 0.08,
                ..default()
            })
        };
    }
    for handle in &capture.waiting {
        if let Some(bevy::asset::LoadState::Failed(error)) = assets.get_load_state(handle.id()) {
            panic!("{error}");
        }
        if !assets.is_loaded_with_dependencies(handle.id()) {
            return;
        }
    }
    capture.frame += 1;
    if capture.frame == 45
        && let Some(path) = capture.output.take()
    {
        let mut save = save_to_disk(path.clone());
        commands
            .spawn(Screenshot::image(
                capture.target.clone().expect("file capture target"),
            ))
            .observe(
                move |event: On<ScreenshotCaptured>,
                      mut state: ResMut<Capture>,
                      mut exit: MessageWriter<AppExit>| {
                    let blank = event.image.data.as_ref().is_none_or(|bytes| {
                        bytes
                            .as_chunks::<4>()
                            .0
                            .iter()
                            .step_by(97)
                            .all(|pixel| pixel[..3] == [0; 3])
                    });
                    if blank {
                        assert!(state.retries < 3, "Preview rendered an empty frame");
                        state.retries += 1;
                        state.frame = 0;
                        state.output = Some(path.clone());
                    } else {
                        save(event);
                        exit.write(AppExit::Success);
                    }
                },
            );
    } else if keys.just_pressed(KeyCode::Space) {
        commands
            .spawn(Screenshot::primary_window())
            .observe(save_to_disk(format!("{name}.png")));
    }
}
