use crate::{
    BASE_FOV, BROOM, Frame, HouseTool, Session, Stone,
    physics::{
        AIM_MAX, AIM_MIN, PracticeEdit, RADIUS, ROCKS_PER_COLOR, TEE, open_spot, release_speed,
        release_spin,
    },
    send,
};
use bevy::{
    picking::pointer::{PointerAction, PointerId, PointerInput},
    prelude::*,
    render::render_resource::Extent3d,
    ui::FocusPolicy,
    window::{PrimaryWindow, WindowFocused},
};
use serde_json::json;
use std::f32::consts::{FRAC_PI_2, FRAC_PI_4};

const HOUSE: f32 = 16.25;
const RELEASE: Vec2 = Vec2::new(0., -20.8);
const MIN_PULL: f32 = 0.025;
const ROCK_HEIGHT: f32 = 0.195;
pub(crate) const SHOT: [f32; 4] = [0., 0.76, 22.42, 0.268];
const INK: Color = Color::srgb_u8(7, 57, 90);
const NAVY: Color = Color::srgb_u8(16, 47, 84);

pub struct InputPlugin;

impl Plugin for InputPlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<Controls>()
            .add_systems(Startup, setup_guide)
            .add_systems(Update, (input, frame, guide, rotation_badge).chain());
    }
}

#[derive(Default, Clone, Copy)]
struct ShotZoom {
    progress: f32,
}

impl ShotZoom {
    fn advance(&mut self, pulling: bool, dt: f32) {
        let duration = if pulling { 0.32 } else { -0.2 };
        self.progress = (self.progress + dt / duration).clamp(0., 1.);
    }

    fn eased(self) -> f32 {
        self.progress * self.progress * (3. - 2. * self.progress)
    }

    fn fov(self) -> f32 {
        let magnification = 1. + self.eased();
        2. * ((BASE_FOV * 0.5).tan() / magnification).atan()
    }

    fn camera(self) -> [f32; 4] {
        let mut camera = SHOT;
        // Frame the broom below the scoreboard and the rock above the view buttons.
        camera[2] += 0.32 * self.eased();
        camera[3] -= 0.06 * self.eased();
        camera
    }
}

struct Screen {
    size: Vec2,
    focal: f32,
    house_scale: f32,
    house_center: f32,
    house_size: Vec2,
}

impl Screen {
    fn new(size: Vec2, practice: bool) -> Self {
        let size = size.max(Vec2::ONE);
        let house_size = Vec2::new(5.2, if practice { 12.8 } else { 11.8 });
        Self {
            size,
            focal: size.y / (2. * (BASE_FOV * 0.5).tan()),
            house_scale: (size / house_size).min_element(),
            house_center: if practice { 15.1 } else { HOUSE },
            house_size,
        }
    }

    fn with_zoom(mut self, zoom: ShotZoom) -> Self {
        self.focal = self.size.y / (2. * (zoom.fov() * 0.5).tan());
        self
    }

    fn ice(&self, pos: Vec2) -> Vec2 {
        let offset = (pos - self.size * 0.5) / self.house_scale;
        Vec2::new(offset.x, self.house_center - offset.y)
    }

    fn pick<'a>(&self, stones: &'a [Stone], pos: Vec2) -> Option<&'a Stone> {
        let point = self.ice(pos);
        let radius = RADIUS.max(17. / self.house_scale);
        let distance = |stone: &Stone| point.distance_squared(Vec2::new(stone.x, stone.z));
        stones
            .iter()
            .filter(|stone| distance(stone) <= radius * radius)
            .min_by(|first, second| distance(first).total_cmp(&distance(second)))
    }

    fn project(&self, camera: &[f32], point: Vec2, height: f32) -> Vec2 {
        let forward = camera[2] + point.y;
        let down = camera[1] - height;
        let (sin, cos) = camera[3].sin_cos();
        let scale = self.focal / (forward * cos + down * sin);
        self.size * 0.5 + Vec2::new(point.x - camera[0], down * cos - forward * sin) * scale
    }
}

pub(super) fn shot_origin(size: Vec2) -> Vec2 {
    Screen::new(size, false).project(&SHOT, RELEASE, ROCK_HEIGHT)
}

const HANDLE_RIGHT: f32 = -FRAC_PI_4;
const HANDLE_LEFT: f32 = -3. * FRAC_PI_4;

fn sweep_yaw(stroke: Vec2, previous: f32) -> f32 {
    // Ignore tiny reversals and near-axis strokes. Both directions along
    // a diagonal have the same sign product in sheet coordinates.
    let delta = stroke.abs();
    if stroke.length_squared() < 16. || delta.min_element() * 3. <= delta.max_element() {
        previous
    } else if stroke.x * stroke.y > 0. {
        HANDLE_LEFT
    } else {
        HANDLE_RIGHT
    }
}

fn sweep_broom(frame: &mut Frame, stone: Vec2, offset: Vec2, yaw: f32) {
    piece(frame, BROOM, stone + Vec2::new(0., 0.58) + offset, -yaw, 1.);
}

#[derive(Clone, Copy)]
enum RockDrag {
    Add(u8),
    Move(u64, Vec2),
    Remove(u64),
}

impl RockDrag {
    fn preview(self, screen: &Screen, stones: &[Stone], pos: Vec2) -> Option<PracticeEdit> {
        let (ignore, point) = match self {
            Self::Remove(id) => {
                return screen
                    .pick(stones, pos)
                    .filter(|stone| stone.id == id)
                    .map(|_| PracticeEdit::Remove { id });
            }
            Self::Move(id, offset) => (id, screen.ice(pos) + offset),
            Self::Add(_) => (0, screen.ice(pos)),
        };
        let (x, z) = (point.x, point.y);
        let others = stones
            .iter()
            .filter(|stone| stone.id != ignore)
            .map(|stone| (stone.x, stone.z));
        if !open_spot(x, z, others) {
            return None;
        }
        Some(match self {
            Self::Add(team) => PracticeEdit::Add { team, x, z },
            Self::Move(id, _) => PracticeEdit::Move { id, x, z },
            Self::Remove(_) => unreachable!(),
        })
    }
}

#[derive(Clone, Copy, Default)]
struct Drag {
    id: PointerId,
    position: Vec2,
    angle: f32,
    power: f32,
    rock: Option<RockDrag>,
}

#[derive(Resource)]
struct Controls {
    phase: Option<(u64, bool, bool)>,
    broom: Vec2,
    drag: Option<Drag>,
    zoom: ShotZoom,
    preview: Option<PracticeEdit>,
    pending: Option<f64>,
    stroke: Vec2,
    brush_offset: Vec2,
    brush_yaw: f32,
    brushed: f64,
    hint_until: f64,
}

impl Default for Controls {
    fn default() -> Self {
        Self {
            phase: None,
            broom: Vec2::new(0., TEE),
            drag: None,
            zoom: default(),
            preview: None,
            pending: None,
            stroke: Vec2::ZERO,
            brush_offset: Vec2::ZERO,
            brush_yaw: HANDLE_RIGHT,
            brushed: f64::NEG_INFINITY,
            hint_until: 0.,
        }
    }
}

type HitRegion = (
    &'static ComputedNode,
    &'static UiGlobalTransform,
    &'static InheritedVisibility,
    &'static FocusPolicy,
    Option<&'static Pickable>,
    Option<&'static CalculatedClip>,
);

fn input(
    window: Single<&Window, With<PrimaryWindow>>,
    time: Res<Time<Real>>,
    session: Res<Session>,
    mut controls: ResMut<Controls>,
    (mut pointers, mut focus): (MessageReader<PointerInput>, MessageReader<WindowFocused>),
    buttons: Query<HitRegion>,
    mut sweep_tick: Local<u64>,
) {
    let c = &mut *controls;
    let now = time.elapsed_secs_f64();
    let tick = (now * 20.) as u64;
    let flush = tick != *sweep_tick;
    *sweep_tick = tick;
    let lost_focus = focus.read().any(|event| !event.focused);
    let Some(state) = session.state.as_ref() else {
        *c = default();
        pointers.clear();
        return;
    };
    let game = &state.game;
    let phase = (state.revision, game.moving, session.shot);
    let enabled = session.loaded
        && session.connected
        && !session.blocked
        && !lost_focus
        && state.started
        && game.winner.is_none()
        && state.my_turn()
        && (game.practice || game.moving || state.online == [true, true]);
    if !game.practice && c.phase.is_none_or(|old| old.0 != state.revision) {
        c.broom = state.aim.into();
    }
    if !enabled || c.phase != Some(phase) {
        *c = Controls {
            phase: Some(phase),
            broom: c.broom,
            ..default()
        };
    }
    if !enabled {
        pointers.clear();
        return;
    }
    let screen = Screen::new(window.size(), game.practice).with_zoom(c.zoom);
    if c.pending
        .is_some_and(|received| received != session.received)
    {
        c.preview = None;
        c.pending = None;
    }
    let mut aimed = false;
    for event in pointers.read() {
        let pos = event.location.position;
        match event.action {
            PointerAction::Press(PointerButton::Primary) if c.drag.is_none() => {
                let point = event.location.position * window.scale_factor();
                if buttons
                    .iter()
                    .any(|(node, transform, visible, focus, pickable, clip)| {
                        visible.get()
                            && (*focus == FocusPolicy::Block
                                || pickable.is_some_and(|p| p.should_block_lower))
                            && node.contains_point(*transform, point)
                            && clip.is_none_or(|clip| clip.contains_point(point))
                    })
                {
                    continue;
                }
                if session.shot
                    && !game.moving
                    && pos.distance(screen.project(&c.zoom.camera(), RELEASE, ROCK_HEIGHT * 0.5))
                        > (screen.size.y * 0.085).max(42.)
                {
                    c.hint_until = now + 3.5;
                    continue;
                }
                if game.practice && session.shot && !game.moving && !state.available(game.turn) {
                    continue;
                }
                let rock = if game.practice && !session.shot && !game.moving {
                    match (session.tool, screen.pick(&game.stones, pos)) {
                        (HouseTool::Remove, Some(stone)) => Some(RockDrag::Remove(stone.id)),
                        (_, Some(stone)) => Some(RockDrag::Move(
                            stone.id,
                            Vec2::new(stone.x, stone.z) - screen.ice(pos),
                        )),
                        (HouseTool::Add(team), None) if state.available(team as usize) => {
                            Some(RockDrag::Add(team))
                        }
                        (HouseTool::Aim, None) => None,
                        _ => continue,
                    }
                } else {
                    None
                };
                c.preview = None;
                c.pending = None;
                c.hint_until = 0.;
                c.drag = Some(Drag {
                    id: event.pointer_id,
                    position: pos,
                    rock,
                    ..default()
                });
            }
            PointerAction::Cancel => {
                if c.drag.is_some_and(|drag| drag.id == event.pointer_id) {
                    c.drag = None;
                    c.preview = None;
                }
                continue;
            }
            PointerAction::Move { .. } | PointerAction::Release(PointerButton::Primary) => {}
            _ => continue,
        }
        let Some(drag) = c.drag.as_mut().filter(|d| d.id == event.pointer_id) else {
            continue;
        };
        let delta = pos - drag.position;
        if game.moving {
            if delta != Vec2::ZERO && !game.telemetry.contact {
                let motion = Vec2::new(delta.x, -delta.y);
                c.stroke += motion;
                c.brush_offset = (c.brush_offset + motion * (2. / screen.size.min_element()))
                    .clamp_length_max(0.25);
                c.brushed = now;
            }
            drag.position = pos;
        } else if session.shot {
            drag.angle = (-delta.x / screen.size.x.min(700.) * 0.55).clamp(-0.1745, 0.1745);
            drag.power = (delta.y / (screen.size.y * 0.31).min(260.)).clamp(0., 1.);
        } else if let Some(rock) = drag.rock {
            let candidate = rock.preview(&screen, &game.stones, pos);
            if candidate.is_some() || !matches!(rock, RockDrag::Move(..)) {
                c.preview = candidate;
            }
        } else {
            c.broom = screen.ice(pos).clamp(AIM_MIN.into(), AIM_MAX.into());
            aimed = true;
        }
        if event.button_just_released(PointerButton::Primary) {
            if let Some(edit) = c.preview {
                state.edit(edit);
                c.pending = Some(session.received);
            } else if !game.moving && session.shot && drag.power > MIN_PULL {
                send(
                    json!({"type":"throw", "angle":drag.angle, "speed":release_speed(drag.power),
                    "clockwise":session.clockwise, "revision":state.revision}),
                );
            }
            c.drag = None;
        }
    }
    if session.shot && !game.moving {
        let pulling = c.drag.is_some_and(|drag| drag.power > MIN_PULL);
        c.zoom.advance(pulling, time.delta_secs());
    }
    if !game.practice
        && !game.moving
        && !session.shot
        && ((flush && c.drag.is_some() && c.broom.to_array() != state.aim)
            || (aimed && c.drag.is_none()))
    {
        send(json!({"type":"aim", "target":c.broom.to_array(), "revision":state.revision}));
    }
    if flush && game.moving && c.stroke != Vec2::ZERO {
        let distance = (screen.size.min_element() * 0.09)
            .max(24.)
            .max(c.stroke.length());
        let stroke = c.stroke / distance;
        c.brush_yaw = sweep_yaw(c.stroke, c.brush_yaw);
        let brush = [c.brush_offset.x, c.brush_offset.y, c.brush_yaw];
        send(
            json!({"type":"sweep", "brush":brush, "dx":stroke.x, "dy":stroke.y, "revision":state.revision}),
        );
        c.stroke = Vec2::ZERO;
    }
}

fn piece(frame: &mut Frame, slot: usize, position: Vec2, spin: f32, scale: f32) {
    let offset = 4 + 4 * slot;
    frame.0[offset..offset + 4].copy_from_slice(&[position.x, position.y, spin, scale]);
}

fn frame(
    window: Single<&Window, With<PrimaryWindow>>,
    mut projection: Single<&mut Projection, With<crate::MainView>>,
    time: Res<Time<Real>>,
    session: Res<Session>,
    controls: Res<Controls>,
    mut frame: ResMut<Frame>,
) {
    frame.0.fill(0.);
    let Some(state) = &session.state else {
        return;
    };
    let game = &state.game;
    let screen = Screen::new(window.size(), game.practice);
    let now = time.elapsed_secs_f64();
    let mix = ((now - session.received) / 0.05).clamp(0., 1.) as f32;
    let mut slots = [0, ROCKS_PER_COLOR];
    let mut chase = None;
    for stone in &game.stones {
        let old = session
            .previous
            .as_ref()
            .and_then(|s| s.game.stones.iter().find(|old| old.id == stone.id))
            .unwrap_or(stone);
        let pos = match controls.preview {
            Some(PracticeEdit::Move { id, x, z }) if id == stone.id => Vec2::new(x, z),
            _ if game.practice && !game.moving => Vec2::new(stone.x, stone.z),
            _ => Vec2::new(old.x, old.z).lerp(Vec2::new(stone.x, stone.z), mix),
        };
        let spin = old.spin + mix * (stone.spin - old.spin);
        piece(&mut frame, slots[stone.team], pos, spin, 1.);
        slots[stone.team] += 1;
        if Some(stone.id) == game.delivered {
            chase = Some(pos);
        }
    }
    if let Some(PracticeEdit::Add { team, x, z }) = controls.preview
        && state.available(team as usize)
    {
        piece(&mut frame, slots[team as usize], Vec2::new(x, z), 0., 1.);
    }
    let camera = if let Some(pos) = chase.filter(|_| game.moving) {
        let gap = (22.65 + pos.y).min(2.8);
        let brush = if state.my_turn() {
            (now - controls.brushed < 0.2).then_some((controls.brush_offset, controls.brush_yaw))
        } else {
            state
                .brush
                .filter(|_| now - session.received < 0.2)
                .map(|pose| {
                    let old = session
                        .previous
                        .as_ref()
                        .and_then(|s| s.brush)
                        .unwrap_or(pose);
                    let offset = Vec2::from_slice(&old).lerp(Vec2::from_slice(&pose), mix);
                    (offset, pose[2])
                })
        };
        if let Some((offset, yaw)) = brush
            && !game.telemetry.contact
        {
            sweep_broom(&mut frame, pos, offset, yaw);
        }
        [pos.x, gap * 0.59, gap - pos.y, 0.32]
    } else if session.shot && !game.moving {
        if state.available(game.turn) {
            piece(
                &mut frame,
                slots[game.turn],
                RELEASE,
                release_spin(session.clockwise),
                1.,
            );
        }
        controls.zoom.camera()
    } else {
        [
            0.,
            screen.focal / screen.house_scale,
            -screen.house_center,
            FRAC_PI_2,
        ]
    };
    let overhead = camera[3] == FRAC_PI_2;
    if overhead != matches!(**projection, Projection::Orthographic(_)) {
        **projection = if overhead {
            Projection::Orthographic(OrthographicProjection {
                scaling_mode: bevy::camera::ScalingMode::AutoMin {
                    min_width: screen.house_size.x,
                    min_height: screen.house_size.y,
                },
                ..OrthographicProjection::default_3d()
            })
        } else {
            crate::perspective()
        };
    }
    if let Projection::Perspective(lens) = &mut **projection {
        lens.fov = controls.zoom.fov();
    }
    frame.0[..4].copy_from_slice(&camera);
    if !game.moving && session.tool == HouseTool::Aim && controls.preview.is_none() {
        piece(
            &mut frame,
            BROOM,
            if state.my_turn() {
                controls.broom
            } else {
                state.aim.into()
            },
            0.,
            1.,
        );
    }
}

#[derive(Component)]
enum Guide {
    Target,
    Sweep,
    Dashes,
    Arrow,
    Power,
    Hint,
}

#[derive(Component)]
pub(super) struct RotationBadge;

#[derive(Component)]
struct PowerText;

fn texture(width: u32, height: u32, color: impl Fn(u32, u32) -> Color) -> Image {
    let mut image = Image::transparent();
    image.resize(Extent3d {
        width,
        height,
        ..default()
    });
    for y in 0..height {
        for x in 0..width {
            image.set_color_at(x, y, color(x, y)).unwrap();
        }
    }
    image
}

fn setup_guide(mut commands: Commands, mut images: ResMut<Assets<Image>>) {
    let overlay = |part, z| {
        (
            part,
            GlobalZIndex(z),
            Visibility::Hidden,
            Pickable::IGNORE,
            LayoutConfig {
                use_rounding: false,
            },
        )
    };
    let absolute = Node {
        position_type: PositionType::Absolute,
        ..default()
    };
    for (part, width) in [(Guide::Target, 2.), (Guide::Sweep, 4.)] {
        commands.spawn((
            overlay(part, -4),
            Node {
                border_radius: BorderRadius::MAX,
                border: UiRect::all(px(width)),
                ..absolute.clone()
            },
            BorderColor::all(INK),
        ));
    }
    let dashes = images.add(texture(2, 8, |_, y| {
        if y < 3 {
            INK.with_alpha(0.58)
        } else {
            Color::NONE
        }
    }));
    commands.spawn((
        overlay(Guide::Dashes, -3),
        absolute.clone(),
        ImageNode::new(dashes).with_mode(NodeImageMode::Tiled {
            tile_x: false,
            tile_y: true,
            stretch_value: 1.,
        }),
    ));
    let arrow = images.add(texture(18, 16, |x, y| {
        let x = (x as f32 - 8.5).abs();
        let y = y as f32 - 1.;
        let edge = (10. * x - 7.5 * y) / 12.5;
        let distance = edge.max((y - 10.).min(x - 2.5)).max(y - 13.5);
        let fill = Color::srgb_u8(255, 221, 143);
        fill.mix(&INK, (distance + 1.).clamp(0., 1.))
            .with_alpha(0.8 * (1. - distance).clamp(0., 1.))
    }));
    commands.spawn((
        overlay(Guide::Arrow, -2),
        absolute.clone(),
        ImageNode::new(arrow).with_mode(NodeImageMode::Sliced(TextureSlicer {
            border: [0., 0., 12., 2.].into(),
            ..default()
        })),
    ));
    let label = Node {
        border_radius: BorderRadius::all(px(10)),
        align_items: AlignItems::Center,
        justify_content: JustifyContent::Center,
        ..absolute
    };
    let font = TextFont::from_font_size(16.).with_font_weight(FontWeight::BOLD);
    commands.spawn((
        overlay(Guide::Power, -1),
        label.clone(),
        BackgroundColor(NAVY),
        children![(PowerText, Text::default(), font, Pickable::IGNORE)],
    ));
    commands.spawn((
        overlay(Guide::Hint, -1),
        label,
        BackgroundColor(NAVY),
        children![(
            Text::new("Pull back from the rock"),
            TextFont::from_font_size(14.),
            Pickable::IGNORE
        )],
    ));
}

fn guide(
    window: Single<&Window, With<PrimaryWindow>>,
    (ui_scale, time): (Res<UiScale>, Res<Time<Real>>),
    session: Res<Session>,
    controls: Res<Controls>,
    frame: Res<Frame>,
    mut parts: Query<(
        &Guide,
        &mut Node,
        &mut UiTransform,
        &mut Visibility,
        &mut BorderColor,
    )>,
    mut power: Single<&mut Text, With<PowerText>>,
) {
    let screen = Screen::new(
        window.size(),
        session
            .state
            .as_ref()
            .is_some_and(|state| state.game.practice),
    )
    .with_zoom(controls.zoom);
    let now = time.elapsed_secs_f64();
    let active = session.state.as_ref().filter(|s| {
        session.loaded && !session.blocked && s.started && s.game.winner.is_none() && s.my_turn()
    });
    let moving = active.is_some_and(|s| s.game.moving);
    let shot = session.shot && !moving;
    let pull = controls.drag.filter(|_| shot);
    let strength = (1. - (now - controls.brushed) / 0.24).clamp(0., 1.) as f32;
    let project = |point, height| screen.project(&frame.0, point, height);
    let start = project(RELEASE, ROCK_HEIGHT);
    let mut aim = Vec2::ZERO;
    let mut rotation = Rot2::IDENTITY;
    let mut length = 0.;
    if let Some(drag) = pull {
        let z = controls.broom.y;
        aim = project(Vec2::new(drag.angle.tan() * (z - RELEASE.y), z), 0.) - start;
        rotation = Rot2::radians(aim.x.atan2(-aim.y));
        length = aim.length() * drag.power;
        power.set_if_neq(Text::new(format!("{:.1}%", drag.power * 100.)));
    }
    for (part, mut node, mut transform, mut visibility, mut border) in &mut parts {
        let show = active.is_some()
            && match part {
                Guide::Target => {
                    !moving && session.tool == HouseTool::Aim && controls.preview.is_none()
                }
                Guide::Sweep => moving && controls.drag.is_some() && strength > 0.,
                Guide::Hint => shot && now < controls.hint_until,
                _ => pull.is_some(),
            };
        visibility.set_if_neq(if show {
            Visibility::Inherited
        } else {
            Visibility::Hidden
        });
        if !show {
            continue;
        }
        let (center, size, angle) = match part {
            Guide::Target => (
                project(controls.broom, 0.),
                Vec2::splat(26.),
                Rot2::IDENTITY,
            ),
            Guide::Sweep => {
                *border = BorderColor::all(Color::srgb_u8(24, 118, 210).with_alpha(strength));
                (
                    controls.drag.unwrap().position,
                    Vec2::splat(52.),
                    Rot2::IDENTITY,
                )
            }
            Guide::Dashes => (
                start + aim * 0.5,
                Vec2::new(2., aim.length()),
                rotation * Rot2::PI,
            ),
            Guide::Arrow => (
                start + rotation * Vec2::new(0., -0.5 * length - 0.5),
                Vec2::new(18., length + 3.),
                rotation,
            ),
            Guide::Power => (
                start + Vec2::new(71., 0.),
                Vec2::new(72., 30.),
                Rot2::IDENTITY,
            ),
            Guide::Hint => (
                screen.size * Vec2::new(0.5, 0.26),
                Vec2::new(226., 40.),
                Rot2::IDENTITY,
            ),
        };
        let scale = ui_scale.0.recip();
        let pos = center * scale - size * 0.5;
        if node.width != px(size.x) || node.height != px(size.y) {
            node.width = px(size.x);
            node.height = px(size.y);
        }
        transform.set_if_neq(UiTransform {
            translation: Val2::px(pos.x, pos.y),
            scale: Vec2::splat(scale),
            rotation: angle,
        });
    }
}

fn rotation_badge(
    controls: Res<Controls>,
    mut badges: Query<&mut Visibility, With<RotationBadge>>,
) {
    for mut badge in &mut badges {
        badge.set_if_neq(if controls.drag.is_some() || controls.zoom.progress > 0. {
            Visibility::Hidden
        } else {
            Visibility::Inherited
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn practice_picks_nearest_rock_and_previews_only_legal_drops() {
        let stones = [0., 0.3].map(|x| Stone {
            id: if x == 0. { 1 } else { 2 },
            team: 0,
            x,
            z: TEE,
            spin: 0.,
        });
        for size in [
            Vec2::new(390., 780.),
            Vec2::new(844., 390.),
            Vec2::new(360., 950.),
        ] {
            let screen = Screen::new(size, true);
            let camera = [
                0.,
                screen.focal / screen.house_scale,
                -screen.house_center,
                FRAC_PI_2,
            ];
            let project = |x, z| screen.project(&camera, Vec2::new(x, z), 0.);
            let near_second = project(0.25, TEE);
            assert_eq!(screen.pick(&stones, near_second).unwrap().id, 2);
            assert!(
                RockDrag::Remove(1)
                    .preview(&screen, &stones, near_second)
                    .is_none()
            );
            let drag = RockDrag::Move(2, Vec2::new(0.05, 0.));
            assert!(drag.preview(&screen, &stones, project(0., TEE)).is_none());
            let Some(PracticeEdit::Move { id, x, z }) =
                drag.preview(&screen, &stones, project(-1., 14.))
            else {
                panic!("valid guard position rejected");
            };
            assert_eq!(id, 2);
            assert!((x + 0.95).abs() < 1e-4 && (z - 14.).abs() < 1e-4);
            assert!(
                RockDrag::Add(1)
                    .preview(&screen, &stones, project(3., TEE))
                    .is_none()
            );
        }
    }

    #[test]
    fn sweep_handle_tracks_the_diagonal_and_holds_through_horizontal_strokes() {
        let mut yaw = HANDLE_RIGHT;
        for (stroke, expected) in [
            (Vec2::new(30., 0.), HANDLE_RIGHT),
            (Vec2::new(30., 30.), HANDLE_LEFT),
            (Vec2::new(-30., -30.), HANDLE_LEFT),
            (Vec2::new(30., -4.), HANDLE_LEFT),
            (Vec2::new(-30., 0.), HANDLE_LEFT),
            (Vec2::new(-1., 1.), HANDLE_LEFT),
            (Vec2::new(-30., 30.), HANDLE_RIGHT),
            (Vec2::new(30., -30.), HANDLE_RIGHT),
            (Vec2::new(-30., -3.), HANDLE_RIGHT),
        ] {
            yaw = sweep_yaw(stroke, yaw);
            assert_eq!(yaw, expected);
        }
    }

    #[test]
    fn brush_head_moves_ahead_of_the_rock_with_the_handle_trailing() {
        let mut frame = Frame([0.; crate::FRAME_SIZE]);
        let stone = Vec2::new(0.1, 12.);
        let slot = 4 + 4 * BROOM;
        for yaw in [HANDLE_LEFT, HANDLE_RIGHT] {
            for offset in [Vec2::X, -Vec2::X, Vec2::Y, -Vec2::Y] {
                let offset = 0.25 * offset;
                sweep_broom(&mut frame, stone, offset, yaw);
                let head = Vec2::from_slice(&frame.0[slot..]);
                assert!(head.abs_diff_eq(stone + Vec2::new(0., 0.58) + offset, 1e-5));
                assert!(head.y > stone.y);
                let shaft = Quat::from_rotation_y(-frame.0[slot + 2]) * Vec3::X;
                assert!(shaft.z > 0.);
                assert_eq!(shaft.x > 0., yaw == HANDLE_RIGHT);
            }
        }
    }

    #[test]
    fn pull_zoom_is_time_based_and_reversible() {
        for fps in [30, 60, 120] {
            let mut zoom = ShotZoom::default();
            for _ in 0..fps / 10 {
                zoom.advance(true, 1. / fps as f32);
            }
            assert!((zoom.progress - 0.3125).abs() < 1e-5);
            assert!(zoom.fov() < BASE_FOV);
            zoom.advance(true, 1.);
            assert_eq!(zoom.progress, 1.);
            zoom.advance(false, 1.);
            assert_eq!(zoom.camera(), SHOT);
            assert!((zoom.fov() - BASE_FOV).abs() < 1e-6);
        }
    }

    #[test]
    fn zoom_keeps_the_broom_and_delivery_in_frame() {
        let zoom = ShotZoom { progress: 1. };
        for size in [
            Vec2::new(390., 780.),
            Vec2::new(1100., 780.),
            Vec2::new(844., 390.),
        ] {
            let normal = Screen::new(size, false);
            let screen = Screen::new(size, false).with_zoom(zoom);
            assert!((screen.focal / normal.focal - 2.).abs() < 1e-5);
            let camera = zoom.camera();
            for target in [Vec2::from(AIM_MIN), Vec2::from(AIM_MAX)] {
                let tip = screen.project(&camera, target, 0.);
                assert!(tip.x > 0. && tip.x < size.x && tip.y > 0.2 * size.y);
            }
            let rock = screen.project(&camera, RELEASE, 0.);
            assert!(rock.y < 0.8 * size.y);
        }
    }

    #[test]
    fn raised_camera_keeps_target_visible_and_room_for_full_pull() {
        for size in [
            Vec2::new(390., 780.),
            Vec2::new(1100., 780.),
            Vec2::new(844., 390.),
        ] {
            let screen = Screen::new(size, false);
            let target = screen.project(&SHOT, Vec2::new(0., 17.375), 0.);
            let center = screen.project(&SHOT, RELEASE, ROCK_HEIGHT * 0.5);
            assert!(target.y > 0. && target.y < shot_origin(size).y);
            assert!(center.y + size.y * 0.31 < size.y);
            assert_eq!(center.x, size.x * 0.5);
        }
    }
}
