use crate::{MainView, Piece, camera, filter_textures, finish_equipment, lake, network::Session};
use bevy::{
    prelude::*,
    render::view::screenshot::{Screenshot, ScreenshotCaptured, save_to_disk},
};

#[derive(Resource)]
struct Capture {
    waiting: Vec<UntypedHandle>,
    frame: usize,
    retries: u8,
    angle: usize,
    output: Option<String>,
}

const SHOT: [f32; 4] = crate::input::SHOT;
const VIEWS: [(&str, Vec3, Vec3, f32); 11] = [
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
                        title: "Curling | 1–9, 0, R views · Space capture".into(),
                        resolution: (1600, 900).into(),
                        ..default()
                    }),
                    ..default()
                }),
        )
        .add_plugins(lake::LakePlugin)
        .init_resource::<Session>()
        .add_systems(Startup, (camera, setup).chain())
        .add_systems(Last, filter_textures)
        .add_systems(Update, (finish_equipment, capture))
        .run();
}

fn setup(mut commands: Commands, assets: Res<AssetServer>, lake: lake::LakeAssets) {
    let mut args = std::env::args().skip(1).peekable();
    let map = if args.next_if(|arg| arg == "mars").is_some() {
        crate::map::Map::Mars
    } else if args.next_if(|arg| arg == "nyc").is_some() {
        crate::map::Map::Nyc
    } else if args.next_if(|arg| arg == "desert").is_some() {
        crate::map::Map::Desert
    } else {
        crate::map::Map::Lake
    };
    let mut waiting = lake.spawn(&mut commands, &assets, map);
    let rock: Handle<WorldAsset> = assets.load(GltfAssetLabel::Scene(0).from_asset("rock.glb"));
    for (index, across, along) in [
        (0, 0., 20.8),
        (1, -0.32, -17.41),
        (8, 0.23, -17.12),
        (9, -0.85, -16.4),
    ] {
        commands.spawn((
            WorldAssetRoot(rock.clone()),
            Piece(index),
            Transform::from_xyz(across, 0.001, along),
        ));
    }
    waiting.push(rock.untyped());
    let view = args.next().unwrap_or_else(|| "lake".into());
    commands.insert_resource(Capture {
        waiting,
        frame: 0,
        retries: 0,
        angle: VIEWS.iter().position(|entry| entry.0 == view).expect(
            "Use lake, shot, fire, house, ice, cabin, valley, taxi, wreck, crash or rubble",
        ),
        output: args.next(),
    });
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
        commands.spawn(Screenshot::primary_window()).observe(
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
