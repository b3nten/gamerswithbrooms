use crate::{
    HouseTool, RinkLoad, Session, copy_code, leave,
    map::Map,
    network::State,
    physics::{PracticeEdit, Tuning},
    send,
};
use bevy::{
    input::keyboard::{Key, KeyboardInput},
    picking::{PickingSystems, hover::PickingInteraction},
    prelude::*,
    render::render_resource::{Extent3d, TextureDimension, TextureFormat},
};
use serde_json::json;

pub struct UiPlugin;

impl Plugin for UiPlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<Menu>()
            .add_systems(Startup, artwork)
            .add_systems(
                PreUpdate,
                input
                    .after(PickingSystems::Last)
                    .after(crate::network::network),
            )
            .add_systems(Update, (render, hover, clock, readout));
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Field {
    Name,
    Code,
}

#[derive(Clone, Copy, Default, PartialEq, Eq)]
enum Dialog {
    #[default]
    None,
    Options,
    Physics,
    Confirm,
    Guide(bool),
    Venues,
    Keys,
}

#[derive(Clone, Copy, Default, PartialEq, Eq)]
enum Mode {
    #[default]
    Create,
    Practice,
    Join,
}

#[derive(Component, Clone, Copy)]
enum Action {
    Tab(Mode),
    SetMap(Map),
    Tool(HouseTool),
    Color(u8),
    ClearIce,
    Edit(Field),
    Keyboard(Field),
    Step(usize, i8),
    Tick,
    Submit,
    Copy,
    RetryRink,
    Leave,
    Scores,
    View(bool),
    Spin,
    Adjust(usize, i8),
    ResetPhysics,
    ApplyPhysics,
    Debug,
    Show(Dialog),
    Close,
    Forfeit,
    Type(char),
    Delete,
    Clear,
    Shift,
    Done,
    Blur,
}

#[derive(Resource)]
struct Menu {
    map: Map,
    mode: Mode,
    guest: String,
    name: String,
    code: String,
    field: Option<Field>,
    cursor: usize,
    selected: bool,
    shift: bool,
    rules: [u8; 3],
    tick: bool,
    expanded: bool,
    debug: bool,
    draft: Tuning,
    dialog: Dialog,
    message: &'static str,
    until: f64,
}

impl Default for Menu {
    fn default() -> Self {
        Self {
            map: Map::Lake,
            mode: Mode::Create,
            guest: String::new(),
            name: String::new(),
            code: String::new(),
            field: None,
            cursor: 0,
            selected: false,
            shift: true,
            rules: [6, 5, 2],
            tick: true,
            expanded: false,
            debug: false,
            draft: Tuning::default(),
            dialog: Dialog::None,
            message: "",
            until: 0.,
        }
    }
}

impl Menu {
    fn value(&self, field: Field) -> &str {
        match field {
            Field::Name => &self.name,
            Field::Code => &self.code,
        }
    }

    fn focus(&mut self, field: Field) {
        self.field = Some(field);
        self.cursor = self.value(field).len();
        self.selected = false;
        self.shift = self.cursor == 0;
    }

    fn type_key(&mut self, key: Action) {
        let Some(field) = self.field else { return };
        let text = match field {
            Field::Name => &mut self.name,
            Field::Code => &mut self.code,
        };
        if self.selected || matches!(key, Action::Clear) {
            text.clear();
            self.cursor = 0;
            self.selected = false;
        }
        match key {
            Action::Delete if self.cursor > 0 => {
                self.cursor -= 1;
                text.remove(self.cursor);
            }
            Action::Type(c)
                if field == Field::Code && text.len() < 6 && c.is_ascii_alphanumeric() =>
            {
                text.insert(self.cursor, c.to_ascii_uppercase());
                self.cursor += 1;
            }
            Action::Type(c)
                if field == Field::Name && text.len() < 20 && c.is_ascii() && !c.is_control() =>
            {
                text.insert(self.cursor, c);
                self.cursor += 1;
                self.shift = false;
            }
            _ => (),
        }
    }

    fn notify(&mut self, text: &'static str, now: f64) {
        self.message = text;
        self.until = now + 2.5;
    }

    fn activate(&mut self, action: Action, touch: bool, session: &mut Session, now: f64) {
        use Action::*;
        self.message = "";
        match action {
            Tab(mode) => {
                self.mode = mode;
                match mode {
                    Mode::Join => self.focus(Field::Code),
                    Mode::Create => self.focus(Field::Name),
                    Mode::Practice => self.field = None,
                }
            }
            Edit(field) | Keyboard(field) => {
                self.focus(field);
                if touch || matches!(action, Keyboard(_)) {
                    self.dialog = Dialog::Keys;
                }
            }
            Step(i, delta) => {
                let (min, max) = [(2, 8), (1, 10), (0, self.rules[0] * 2 - 1)][i];
                self.rules[i] = self.rules[i].saturating_add_signed(delta).clamp(min, max);
                if i == 0 {
                    self.rules[2] = (3 * self.rules[0]).div_ceil(2).saturating_sub(7);
                }
            }
            SetMap(map) => {
                self.map = map;
                self.dialog = Dialog::None;
            }
            Tick => self.tick = !self.tick,
            Submit => {
                let name = if self.name.trim().is_empty() {
                    &self.guest
                } else {
                    self.name.trim()
                };
                if !session.connected {
                    self.notify("Waiting for connection", now);
                } else if self.mode == Mode::Join {
                    if self.code.len() == 6 {
                        send(json!({"type":"join", "name":name, "code": self.code}));
                    } else {
                        self.focus(Field::Code);
                        self.notify("Enter the six-character room code", now);
                    }
                } else {
                    let [rocks, ends, guard] = self.rules;
                    send(json!({
                        "type": "create",
                        "map": self.map,
                        "practice": self.mode == Mode::Practice,
                        "name": name,
                        "rocks": rocks,
                        "ends": ends,
                        "guard": guard,
                        "tick": self.tick,
                    }));
                }
            }
            Copy => {
                if let Some(state) = session.state.as_ref() {
                    copy_code(&state.code);
                    self.notify("Room code copied", now);
                }
            }
            RetryRink => crate::network::retry_rink(),
            Leave => leave(),
            Scores => self.expanded = !self.expanded,
            View(shot) => {
                session.shot = shot;
                session.tool = HouseTool::Aim;
            }
            Tool(tool) => {
                session.tool = if tool == session.tool {
                    HouseTool::Aim
                } else {
                    tool
                };
            }
            Color(team) => {
                if let Some(state) = &session.state
                    && session.connected
                {
                    state.edit(PracticeEdit::Color { team });
                }
            }
            ClearIce => {
                if let Some(state) = &session.state
                    && session.connected
                {
                    state.edit(PracticeEdit::Clear);
                }
                self.dialog = Dialog::None;
                session.tool = HouseTool::Aim;
            }
            Spin => session.clockwise = !session.clockwise,
            Debug => self.debug = !self.debug,
            Adjust(index, delta) => {
                let mut tuning = self.draft;
                let (value, step) = match index {
                    0 => (&mut tuning.drag, 0.01),
                    1 => (&mut tuning.curl, 0.01),
                    2 => (&mut tuning.carry, 0.025),
                    _ => (&mut tuning.steering, 0.05),
                };
                *value = ((*value + step * f32::from(delta)) * 1000.).round() / 1000.;
                if tuning.valid() {
                    self.draft = tuning;
                }
            }
            ResetPhysics => self.draft = Tuning::default(),
            ApplyPhysics => {
                if let Some(state) = &session.state
                    && state.seat == 0
                    && !state.game.moving
                    && session.connected
                    && state.game.tuning != self.draft
                {
                    send(json!({"type":"tune", "revision":state.revision, "tuning":self.draft}));
                }
                self.dialog = Dialog::None;
            }
            Show(dialog) => {
                if dialog == Dialog::Physics
                    && let Some(state) = &session.state
                {
                    self.draft = state.game.tuning;
                }
                self.dialog = dialog;
            }
            Close => {
                self.dialog = match self.dialog {
                    Dialog::Guide(_) | Dialog::Physics if session.state.is_some() => {
                        Dialog::Options
                    }
                    _ => Dialog::None,
                }
            }
            Forfeit => {
                if session.connected {
                    send(json!({"type":"forfeit"}));
                } else {
                    self.notify("Waiting for connection", now);
                }
                self.dialog = Dialog::None;
            }
            Type(_) | Delete | Clear => self.type_key(action),
            Shift => self.shift = !self.shift,
            Done => {
                self.dialog = Dialog::None;
                if self.field == Some(Field::Code) && self.code.len() == 6 {
                    self.activate(Submit, touch, session, now);
                }
            }
            Blur => self.field = None,
        }
    }
}

fn finished(s: &State) -> bool {
    s.game.winner.is_some() || s.reason.is_some()
}

fn input(
    mut menu: ResMut<Menu>,
    mut session: ResMut<Session>,
    time: Res<Time<Real>>,
    mut presses: MessageReader<PointerPress>,
    buttons: Query<&Action>,
    mut keyboard: MessageReader<KeyboardInput>,
    keys: Res<ButtonInput<KeyCode>>,
) {
    let now = time.elapsed_secs_f64();
    if menu.guest.is_empty() {
        menu.guest = format!("Guest {:04}", time.startup().elapsed().as_micros() % 10000);
    }
    if !menu.message.is_empty() && now >= menu.until {
        menu.message = "";
    }
    let mut pressed_ui = false;
    for press in presses
        .read()
        .filter(|p| p.button == PointerButton::Primary)
    {
        if let Ok(&action) = buttons.get(press.entity) {
            pressed_ui = true;
            menu.activate(action, press.pointer.id.is_touch(), &mut session, now);
        }
    }
    let shortcut = keys.any_pressed([
        KeyCode::ControlLeft,
        KeyCode::ControlRight,
        KeyCode::SuperLeft,
        KeyCode::SuperRight,
    ]);
    for key in keyboard.read().filter(|k| k.state.is_pressed()) {
        if key.key_code == KeyCode::Escape {
            if menu.dialog != Dialog::None {
                menu.activate(Action::Close, false, &mut session, now);
            } else if session.state.is_some() {
                menu.dialog = Dialog::Options;
            } else {
                menu.field = None;
            }
            continue;
        }
        if key.key_code == KeyCode::KeyD && !key.repeat && !shortcut && session.state.is_some() {
            menu.debug = !menu.debug;
        }
        if session.state.is_some() || !matches!(menu.dialog, Dialog::None | Dialog::Keys) {
            continue;
        }
        if key.key_code == KeyCode::Tab {
            if menu.mode == Mode::Practice {
                continue;
            }
            let code = menu.mode == Mode::Join && menu.field == Some(Field::Name);
            menu.focus(if code { Field::Code } else { Field::Name });
            continue;
        }
        if matches!(key.key_code, KeyCode::Enter | KeyCode::NumpadEnter) && !key.repeat {
            let action = if menu.dialog == Dialog::Keys {
                Action::Done
            } else {
                Action::Submit
            };
            menu.activate(action, false, &mut session, now);
            continue;
        }
        let Some(field) = menu.field else { continue };
        let len = menu.value(field).len();
        if shortcut {
            if key.key_code == KeyCode::KeyA {
                menu.selected = true;
            }
            continue;
        }
        match key.key_code {
            KeyCode::Backspace => menu.type_key(Action::Delete),
            KeyCode::Delete if menu.selected => menu.type_key(Action::Clear),
            KeyCode::Delete if menu.cursor < len => {
                menu.cursor += 1;
                menu.type_key(Action::Delete);
            }
            KeyCode::ArrowLeft | KeyCode::ArrowRight | KeyCode::Home | KeyCode::End => {
                menu.cursor = match key.key_code {
                    KeyCode::Home => 0,
                    KeyCode::End => len,
                    KeyCode::ArrowLeft => menu.cursor.saturating_sub(1),
                    _ => (menu.cursor + 1).min(len),
                };
                menu.selected = false;
            }
            _ => {
                let text = match &key.logical_key {
                    Key::Character(s) => s.as_str(),
                    Key::Space => " ",
                    _ => continue,
                };
                for c in text.chars() {
                    menu.type_key(Action::Type(c));
                }
            }
        }
    }
    let overlay = session
        .state
        .as_ref()
        .is_some_and(|s| finished(s) || !s.started);
    if overlay && menu.dialog != Dialog::None {
        menu.dialog = Dialog::None;
    }
    let blocked = overlay || menu.dialog != Dialog::None || pressed_ui;
    if session.blocked != blocked {
        session.blocked = blocked;
    }
}

const fn rgb(c: u32) -> Color {
    Color::srgb_u8((c >> 16) as u8, (c >> 8) as u8, c as u8)
}
const INK: Color = rgb(0x102951);
const NAVY: Color = rgb(0x091e41);
const MUTED: Color = rgb(0x496587);
const BLUE: Color = rgb(0x185ad9);
const SEA: Color = rgb(0x0f418e);
const RED: Color = rgb(0xee354e);
const ICE: Color = rgb(0xe9f2ff);
const SNOW: Color = rgb(0xf5f9fe);
const WHITE: Color = Color::WHITE;
const MINT: Color = rgb(0x55efcc);
const NONE: Color = Color::NONE;

#[derive(Component)]
struct Root;
#[derive(Component)]
struct Clock;
#[derive(Component)]
struct Base(Color);

fn hover(
    mut buttons: Query<
        (&PickingInteraction, &Base, &mut BackgroundColor),
        Changed<PickingInteraction>,
    >,
) {
    for (state, base, mut color) in &mut buttons {
        color.0 = match state {
            PickingInteraction::Hovered => base.0.mix(&BLUE, 0.13),
            PickingInteraction::Pressed => base.0.mix(&INK, 0.23),
            PickingInteraction::None => base.0,
        };
    }
}

fn clock(
    session: Res<Session>,
    mut timer: Query<(&mut Text, &mut TextColor), With<Clock>>,
    mut last: Local<Option<u32>>,
) {
    let Some(state) = &session.state else { return };
    let t = state.clock;
    for (mut text, mut color) in &mut timer {
        if *last != Some(t) || text.is_added() {
            text.0 = format!("{}:{:02}", t / 60, t % 60);
            color.0 = if t <= 10 { rgb(0xff7681) } else { MINT };
            *last = Some(t);
        }
    }
}

#[derive(Component)]
struct Readout;

fn readout(session: Res<Session>, mut labels: Query<&mut Text, With<Readout>>) {
    let Some(state) = &session.state else { return };
    let sample = state.game.telemetry;
    for mut label in &mut labels {
        if !session.is_changed() && !label.is_added() {
            continue;
        }
        let phase = if sample.contact { "CONTACT" } else { "LIVE" };
        label.set_if_neq(Text::new(format!(
            "{phase}   {:.2} m/s   {:+.1} rpm\nCurl {:+.2} deg/s   Sweep {:+.2}\nDrag saved {:.1}%",
            sample.speed,
            sample.spin_rate.to_degrees() / 6.,
            sample.curl_rate.to_degrees(),
            sample.sweep_curl.to_degrees(),
            sample.drag_reduction * 100.
        )));
    }
}

type Area = [f32; 4];
fn at([x, y, w, h]: Area) -> Node {
    Node {
        position_type: PositionType::Absolute,
        left: px(x),
        top: px(y),
        width: px(w),
        height: px(h),
        align_items: AlignItems::Center,
        justify_content: JustifyContent::Center,
        ..default()
    }
}

const PRACTICE_WIDTH: f32 = 344.;

// The perspective camera scales landmarks with viewport height. Leave a
// clear strip around the vanishing point even on tall tablets.
fn compact_delivery(width: f32, height: f32, edge: f32) -> bool {
    width * 0.5 - height * 0.14 < edge + PRACTICE_WIDTH
}

struct Ui<'a, 'w, 's> {
    commands: &'a mut Commands<'w, 's>,
    parent: Entity,
    w: f32,
    h: f32,
    art: &'a Art,
}

impl Ui<'_, '_, '_> {
    fn rect(&mut self, area: Area, radius: f32, color: Color) -> Entity {
        self.commands
            .spawn((
                Node {
                    border_radius: BorderRadius::all(px(radius)),
                    ..at(area)
                },
                BackgroundColor(color),
                Pickable::IGNORE,
                ChildOf(self.parent),
            ))
            .id()
    }

    fn panel(&mut self, area: Area, radius: f32, color: Color) -> Entity {
        let id = self.rect(area, radius, color);
        self.commands.entity(id).insert((
            Pickable::default(),
            Action::Blur,
            BoxShadow::new(NAVY.with_alpha(0.21), px(0), px(8), px(0), px(24)),
        ));
        id
    }

    fn image(&mut self, area: Area, image: &Handle<Image>) -> Entity {
        self.commands
            .spawn((
                at(area),
                ImageNode::new(image.clone()).with_mode(NodeImageMode::Stretch),
                Pickable::IGNORE,
                ChildOf(self.parent),
            ))
            .id()
    }

    fn thumbnail(&mut self, area: Area, image: &Handle<Image>, radius: f32) {
        // Fill the card without stretching the 400 × 256 artwork. Crop
        // wide headers mostly from the sky to keep the fade under the title.
        let half = (128. * area[2] / area[3]).min(200.);
        let crop = (256. - 400. * area[3] / area[2]).max(0.);
        let top = crop * 0.68;
        self.commands.spawn((
            Node {
                border_radius: BorderRadius::all(px(radius)),
                ..at(area)
            },
            ImageNode::new(image.clone())
                .with_rect(Rect::new(200. - half, top, 200. + half, 256. - crop + top))
                .with_mode(NodeImageMode::Stretch),
            Pickable::IGNORE,
            ChildOf(self.parent),
        ));
    }

    fn label(
        &mut self,
        parent: Entity,
        content: impl Into<String>,
        size: f32,
        color: Color,
    ) -> Entity {
        let command = self.commands.spawn((
            Text::new(content),
            TextFont::from_font_size(size).with_font_weight(FontWeight::BOLD),
            TextColor(color),
            TextLayout::no_wrap().with_justify(Justify::Center),
            Pickable::IGNORE,
            ChildOf(parent),
        ));
        command.id()
    }

    fn text(&mut self, area: Area, content: impl Into<String>, size: f32, color: Color) -> Entity {
        let id = self.rect(area, 0., NONE);
        self.label(id, content, size, color)
    }

    fn left(&mut self, area: Area, content: impl Into<String>, size: f32, color: Color) -> Entity {
        let parent = self
            .commands
            .spawn((
                Node {
                    justify_content: JustifyContent::Start,
                    ..at(area)
                },
                Pickable::IGNORE,
                ChildOf(self.parent),
            ))
            .id();
        self.label(parent, content, size, color)
    }

    fn hit(&mut self, id: Entity, action: Action, bg: Color) {
        self.commands.entity(id).insert((
            action,
            Base(bg),
            Pickable::default(),
            bevy::ui::FocusPolicy::Block,
            PickingInteraction::default(),
        ));
    }

    fn button(
        &mut self,
        area: Area,
        action: Action,
        title: &str,
        bg: Color,
        fg: Color,
        size: f32,
    ) -> Entity {
        let id = self.rect(area, 10., bg);
        self.hit(id, action, bg);
        if !title.is_empty() {
            self.label(id, title, size, fg);
        }
        id
    }

    fn primary(&mut self, area: Area, action: Action, title: &str) {
        let id = self.button(area, action, title, BLUE, WHITE, 17.);
        self.commands
            .entity(id)
            .insert(BoxShadow::new(SEA, px(0), px(3), px(0), px(0)));
    }

    fn house(&mut self, x: f32, y: f32, size: f32) {
        for (i, c) in [BLUE, WHITE, RED, WHITE].into_iter().enumerate() {
            let d = size * (1. - i as f32 * 0.265);
            self.rect([x - d / 2., y - d / 2., d, d], d / 2., c);
        }
    }

    fn field(&mut self, area: Area, menu: &Menu, field: Field) {
        let [x, y, w, h] = area;
        let focus = menu.field == Some(field);
        let edge = if focus { BLUE } else { rgb(0xd1dfef) };
        let fill = if focus { WHITE } else { SNOW };
        self.rect(area, 12., edge);
        self.button(
            [x + 2., y + 2., w - 4., h - 4.],
            Action::Edit(field),
            "",
            fill,
            INK,
            16.,
        );
        let text = menu.value(field);
        let size = if field == Field::Code && !text.is_empty() {
            21.
        } else {
            16.
        };
        if text.is_empty() {
            let placeholder = if field == Field::Name {
                &menu.guest
            } else {
                "Enter room code"
            };
            self.left([x + 15., y, w - 62., h], placeholder, 16., MUTED);
        } else {
            if focus && menu.selected {
                self.rect(
                    [
                        x + 11.,
                        y + 8.,
                        text.len() as f32 * size * 0.6 + 6.,
                        h - 16.,
                    ],
                    3.,
                    rgb(0xb5ddff),
                );
            }
            self.left([x + 14., y, w - 62., h], text, size, INK);
        }
        if focus && !menu.selected {
            self.rect(
                [
                    x + 12. + menu.cursor as f32 * size * 0.6,
                    y + 11.,
                    2.,
                    h - 22.,
                ],
                1.,
                BLUE,
            );
        }
        let kx = x + w - 35.;
        self.button(
            [x + w - 46., y + 3., 42., h - 6.],
            Action::Keyboard(field),
            "",
            fill,
            BLUE,
            12.,
        );
        self.rect([kx, y + h * 0.5 - 7., 23., 15.], 3., MUTED);
        for row in 0..2 {
            for col in 0..5 {
                self.rect(
                    [
                        kx + 3. + col as f32 * 3.8,
                        y + h * 0.5 - 4. + row as f32 * 3.5,
                        2.,
                        2.,
                    ],
                    0.5,
                    WHITE,
                );
            }
        }
        self.rect([kx + 6., y + h * 0.5 + 4., 11., 1.8], 0.6, WHITE);
    }

    fn tabs(&mut self, x: f32, y: f32, w: f32, mode: Mode) {
        self.rect([x, y, w, 50.], 14., rgb(0xe6eef9));
        let width = (w - 8.) / 3.;
        for (index, (tab, title)) in [
            (Mode::Create, "Create"),
            (Mode::Practice, "Practice"),
            (Mode::Join, "Join"),
        ]
        .into_iter()
        .enumerate()
        {
            let on = mode == tab;
            let id = self.button(
                [x + 4. + width * index as f32, y + 4., width, 42.],
                Action::Tab(tab),
                title,
                if on { WHITE } else { NONE },
                if on { BLUE } else { MUTED },
                if w < 325. { 14. } else { 16. },
            );
            if on {
                self.commands.entity(id).insert(BoxShadow::new(
                    INK.with_alpha(0.12),
                    px(0),
                    px(2),
                    px(0),
                    px(5),
                ));
            }
        }
    }

    fn rules(&mut self, x: f32, y: f32, w: f32, menu: &Menu) {
        let tile = (w - 16.) / 3.;
        for (i, name) in ["Rocks/team", "Ends", "Free guard"].into_iter().enumerate() {
            let a = x + (tile + 8.) * i as f32;
            self.text(
                [a, y, tile, 18.],
                name,
                if tile < 90. { 12. } else { 13. },
                INK,
            );
            self.rect([a, y + 26., tile, 44.], 10., ICE);
            let edge = (tile - 22.) * 0.5;
            for (dx, label, d) in [(0., "-", -1), (tile - edge, "+", 1)] {
                self.button(
                    [a + dx, y + 26., edge, 44.],
                    Action::Step(i, d),
                    label,
                    ICE,
                    BLUE,
                    20.,
                );
            }
            self.text(
                [a + edge, y + 26., 22., 44.],
                menu.rules[i].to_string(),
                17.,
                NAVY,
            );
        }
        self.button([x, y + 76., w, 46.], Action::Tick, "", WHITE, INK, 14.);
        self.left([x, y + 76., w - 56., 46.], "No-tick rule", 14., INK);
        self.rect(
            [x + w - 46., y + 86., 46., 26.],
            13.,
            if menu.tick { BLUE } else { rgb(0xb6c8dd) },
        );
        self.rect(
            [x + w - if menu.tick { 23. } else { 43. }, y + 89., 20., 20.],
            10.,
            WHITE,
        );
    }

    fn lobby(&mut self, menu: &Menu, online: bool) {
        let (w, h) = (self.w, self.h);
        let short = h < 520. && w >= 620.;
        let card_w = (w - 24.).min(if short { 820. } else { 436. });
        let card_h = if short { 286. } else { 430. };
        let card_x = (w - card_w) * 0.5;
        let card_y = (h - card_h) * 0.5 + 6.;
        self.image([0., 0., w, h], &self.art.sky);

        let title_size = (card_w / 10.).min(card_y - 28.).min(42.);
        let title_y = card_y - title_size - 16.;
        if title_y >= 76. {
            self.house(w * 0.5, title_y - 38., 52.);
        }
        self.text(
            [card_x, title_y, card_w, title_size],
            "gamerswithbrooms",
            title_size,
            NAVY,
        );
        let footer = card_y + card_h + (h - card_y - card_h - 40.).min(14.);
        self.button(
            [w * 0.5 - if online { 66. } else { 16. }, footer, 132., 40.],
            Action::Show(Dialog::Guide(false)),
            "How to play",
            NONE,
            NAVY,
            15.,
        );
        if !online {
            self.text([w * 0.5 - 116., footer, 100., 40.], "Offline", 14., INK);
        }
        self.panel([card_x, card_y, card_w, card_h], 22., WHITE);
        let pad = if short || card_w < 390. { 16. } else { 24. };
        let x = card_x + pad;
        let y = card_y + if short { 16. } else { 22. };
        let span = card_w - 2. * pad;
        let go = card_y + card_h - if short { 69. } else { 75. };
        self.tabs(x, y, span, menu.mode);
        if menu.mode == Mode::Practice {
            let center = (y + go) * 0.5;
            if !short {
                self.house(x + span * 0.5, center - 34., 60.);
            }
            let info = center + if short { -24. } else { 12. };
            self.text([x, info, span, 26.], "Solo practice", 20., NAVY);
            self.text(
                [x, info + 32., span, 20.],
                "Place rocks and throw either color.",
                13.,
                MUTED,
            );
            self.text(
                [x, info + 52., span, 20.],
                "No score or shot clock.",
                13.,
                MUTED,
            );
        } else {
            let width = if short { (span - pad) * 0.5 } else { span };
            let name_y = y + if short && menu.mode == Mode::Create {
                63.
            } else if short {
                88.
            } else {
                62.
            };
            self.left([x, name_y, width, 20.], "Your name", 14., INK);
            self.field([x, name_y + 27., width, 46.], menu, Field::Name);
            let right = x + span - width;
            if menu.mode == Mode::Join {
                let code_y = if short { name_y } else { y + 150. };
                self.left([right, code_y, width, 20.], "Room code", 14., INK);
                self.field([right, code_y + 27., width, 46.], menu, Field::Code);
                self.text(
                    [right, code_y + 80., width, 20.],
                    "Use the six-character code from your host.",
                    if width < 310. { 11. } else { 12. },
                    MUTED,
                );
            } else {
                self.rules(right, y + if short { 65. } else { 194. }, width, menu);
            }
        }
        if menu.mode != Mode::Join {
            let narrow = short && menu.mode == Mode::Create;
            let width = if narrow { (span - pad) * 0.5 } else { span };
            let top = if menu.mode == Mode::Practice {
                go - 50.
            } else {
                y + 144.
            };
            self.left([x, top, 54., 40.], "Map", 14., INK);
            let (_, name, photo) = self.art.venues.iter().find(|v| v.0 == menu.map).unwrap();
            self.button(
                [x + 54., top, width - 54., 40.],
                Action::Show(Dialog::Venues),
                "",
                ICE,
                INK,
                15.,
            );
            self.thumbnail([x + 60., top + 4., 50., 32.], photo, 6.);
            self.left([x + 120., top, width - 195., 40.], *name, 15., INK);
            self.text([x + width - 77., top, 73., 40.], "Change", 14., BLUE);
        }
        self.primary(
            [x, go, span, 50.],
            Action::Submit,
            match menu.mode {
                Mode::Join => "Join game",
                Mode::Create => "Create game",
                Mode::Practice => "Start practice",
            },
        );
    }

    fn venues(&mut self, selected: Map) {
        // Keep the same map positions in both orientations. On short screens
        // constrain the panel width as well so the previews keep their aspect.
        let columns = 3;
        let rows = self.art.venues.len().div_ceil(columns);
        let gap = 10.;
        let pad_x = 36. + gap * (columns - 1) as f32;
        let pad_y = 58. + 18. + gap * (rows - 1) as f32;
        let max_h = (self.h - 20. - pad_y) / rows as f32;
        let tile =
            (((self.w - 20.).min(886.) - pad_x) / columns as f32).min(6. + (max_h - 6.) / 0.64);
        let tile_h = (6. + (tile - 6.) * 0.64).max(104.).min(max_h);
        let width = pad_x + tile * columns as f32;
        let height = pad_y + tile_h * rows as f32;
        let [x, y, w, _] = self.shade(height, width);
        self.left([x, y + 8., w - 80., 44.], "Choose a map", 22., NAVY);
        self.button(
            [x + w - 70., y + 8., 70., 44.],
            Action::Close,
            "Cancel",
            NONE,
            BLUE,
            14.,
        );
        for (i, (map, name, photo)) in self.art.venues.iter().enumerate() {
            let active = *map == selected;
            let left = x + (i % columns) as f32 * (tile + gap);
            let top = y + 58. + (i / columns) as f32 * (tile_h + gap);
            self.button(
                [left, top, tile, tile_h],
                Action::SetMap(*map),
                "",
                if active { BLUE } else { ICE },
                WHITE,
                15.,
            );
            self.thumbnail([left + 3., top + 3., tile - 6., tile_h - 6.], photo, 8.);
            let inset = if tile < 130. { 9. } else { 13. };
            self.left(
                [left + inset, top + tile_h - 35., tile - 2. * inset, 28.],
                *name,
                if tile < 180. { 15. } else { 18. },
                WHITE,
            );
            if active {
                self.rect([left + tile - 34., top + 10., 24., 24.], 12., WHITE);
                self.house(left + tile - 22., top + 22., 20.);
            }
        }
    }

    fn shade(&mut self, height: f32, width: f32) -> Area {
        let w = width.min(self.w - 20.);
        let x = (self.w - w) / 2.;
        let y = (self.h - height) / 2.;
        let bg = self.rect([0., 0., self.w, self.h], 0., NAVY.with_alpha(0.65));
        self.commands
            .entity(bg)
            .insert((Pickable::default(), Action::Close));
        self.panel([x, y, w, height], 22., WHITE);
        [x + 18., y, w - 36., height]
    }

    fn keyboard(&mut self, menu: &Menu) {
        let field = menu.field.unwrap_or(Field::Name);
        let code = field == Field::Code;
        let [x, y, w, _] = self.shade(370., 510.);
        self.left(
            [x, y + 10., w - 40., 34.],
            if code { "Room code" } else { "Your name" },
            18.,
            INK,
        );
        self.button(
            [x + w - 38., y + 7., 38., 36.],
            Action::Close,
            "X",
            ICE,
            SEA,
            15.,
        );
        self.field([x, y + 50., w, 46.], menu, field);
        let rows = if code {
            ["23456789", "ABCDEFGH", "JKLMNPQR", "STUVWXYZ"]
        } else {
            ["1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
        };
        let key = (w + 4.) / rows[0].len() as f32;
        for (row, letters) in rows.iter().enumerate() {
            let start = x + (w + 4. - key * letters.len() as f32) / 2.;
            for (col, c) in letters.chars().enumerate() {
                let ch = if code || menu.shift {
                    c
                } else {
                    c.to_ascii_lowercase()
                };
                self.button(
                    [
                        start + col as f32 * key,
                        y + 108. + row as f32 * 48.,
                        key - 4.,
                        43.,
                    ],
                    Action::Type(ch),
                    &ch.to_string(),
                    ICE,
                    INK,
                    18.,
                );
            }
        }
        let controls = if code {
            vec![
                (Action::Clear, "Clear"),
                (Action::Delete, "Del"),
                (
                    Action::Done,
                    if menu.code.len() == 6 { "Join" } else { "Done" },
                ),
            ]
        } else {
            vec![
                (Action::Shift, "Aa"),
                (Action::Type(' '), "Space"),
                (Action::Delete, "Del"),
                (Action::Done, "Done"),
            ]
        };
        let size = (w + 5.) / controls.len() as f32;
        for (i, (a, text)) in controls.into_iter().enumerate() {
            self.button(
                [x + i as f32 * size, y + 306., size - 5., 46.],
                a,
                text,
                if matches!(a, Action::Done) { BLUE } else { INK },
                WHITE,
                15.,
            );
        }
    }

    fn options(&mut self, state: &State) {
        let [x, y, w, _] = self.shade(354., 408.);
        if state.game.practice {
            self.text([x, y + 17., w, 38.], "Solo practice", 26., INK);
            self.text(
                [x, y + 61., w, 23.],
                "Drag rocks in House. Tap empty ice to aim.",
                12.,
                MUTED,
            );
            if !state.game.moving {
                self.button(
                    [x, y + 97., w, 48.],
                    Action::ClearIce,
                    "Clear all rocks",
                    ICE,
                    SEA,
                    15.,
                );
            }
        } else {
            self.text([x, y + 17., w, 38.], "Match menu", 26., INK);
            self.text(
                [x, y + 61., w, 23.],
                format!("ROOM {}", state.code),
                15.,
                BLUE,
            );
            self.text(
                [x, y + 91., w, 21.],
                format!("{} ends  /  {} rocks per team", state.ends, state.rocks),
                14.,
                MUTED,
            );
            self.text(
                [x, y + 114., w, 21.],
                format!(
                    "Free guard: {}  /  No-tick: {}",
                    state.guard,
                    if state.tick { "on" } else { "off" }
                ),
                14.,
                MUTED,
            );
        }
        self.button(
            [x, y + 155., w * 0.43, 48.],
            Action::Show(Dialog::Guide(false)),
            "How to play",
            ICE,
            SEA,
            14.,
        );
        self.button(
            [x + w * 0.43 + 8., y + 155., w * 0.57 - 8., 48.],
            Action::Show(Dialog::Physics),
            "Physics & debug",
            ICE,
            SEA,
            14.,
        );
        self.button(
            [x, y + 213., w, 48.],
            if state.game.practice {
                Action::Leave
            } else {
                Action::Show(Dialog::Confirm)
            },
            if state.game.practice {
                "Leave practice"
            } else {
                "Forfeit game"
            },
            rgb(0xffedf0),
            rgb(0xbc2842),
            16.,
        );
        self.primary([x, y + 274., w, 52.], Action::Close, "Resume");
    }

    fn physics(&mut self, state: &State, menu: &Menu) {
        let [left, top, width, _] = self.shade(378., 418.);
        let editable = state.seat == 0 && !state.game.moving;
        let tuning = if editable {
            menu.draft
        } else {
            state.game.tuning
        };
        self.left(
            [left, top + 9., width - 46., 36.],
            "Physics & debug",
            22.,
            NAVY,
        );
        self.button(
            [left + width - 38., top + 8., 38., 36.],
            Action::Close,
            "X",
            ICE,
            SEA,
            15.,
        );
        let note = if state.seat != 0 {
            "Only the host can change room physics."
        } else if state.game.moving {
            "Adjust between shots."
        } else {
            "Changes apply to both colors."
        };
        self.left([left, top + 46., width, 20.], note, 12., MUTED);
        let values = [
            ("Drag (m/s^2)", format!("{:.2}", tuning.drag)),
            ("Base curl", format!("{:.2}", tuning.curl)),
            ("Sweep carry", format!("{:.1}%", tuning.carry * 100.)),
            ("Sweep steering", format!("{:.0}%", tuning.steering * 100.)),
        ];
        for (index, (name, value)) in values.into_iter().enumerate() {
            let row = top + 72. + index as f32 * 47.;
            self.left([left, row, width - 148., 42.], name, 14., INK);
            let start = left + width - 148.;
            if editable {
                for (offset, glyph, delta) in [(0., "-", -1), (106., "+", 1)] {
                    self.button(
                        [start + offset, row, 42., 42.],
                        Action::Adjust(index, delta),
                        glyph,
                        ICE,
                        BLUE,
                        19.,
                    );
                }
            }
            self.text([start + 42., row, 64., 42.], value, 15., SEA);
        }
        self.button(
            [left, top + 265., width, 42.],
            Action::Debug,
            if menu.debug {
                "Live debug (D): ON"
            } else {
                "Live debug (D): OFF"
            },
            if menu.debug { NAVY } else { ICE },
            if menu.debug { MINT } else { SEA },
            15.,
        );
        if editable {
            self.button(
                [left, top + 316., width * 0.44, 44.],
                Action::ResetPhysics,
                "Defaults",
                ICE,
                SEA,
                15.,
            );
            self.primary(
                [left + width * 0.46, top + 316., width * 0.54, 44.],
                Action::ApplyPhysics,
                "Apply",
            );
        } else {
            self.primary(
                [left, top + 316., width, 44.],
                Action::ApplyPhysics,
                "Resume",
            );
        }
    }

    fn confirm(&mut self) {
        let [x, y, w, _] = self.shade(258., 408.);
        self.text([x, y + 19., w, 40.], "Forfeit game?", 26., INK);
        self.text(
            [x, y + 67., w, 22.],
            "Your opponent will win this match.",
            13.,
            MUTED,
        );
        self.button(
            [x, y + 111., w, 48.],
            Action::Forfeit,
            "Yes, forfeit",
            rgb(0xffedf0),
            rgb(0xbc2842),
            16.,
        );
        self.primary([x, y + 174., w, 52.], Action::Close, "Keep playing");
    }

    fn guide(&mut self, rules: bool) {
        let topics = if rules {
            [
                (
                    "Scoring",
                    "Only the closest team scores. Count one point per rock in the house closer than the other team's best. Most points after all ends wins.",
                ),
                (
                    "Hammer",
                    "The hammer marks last throw. Colored dots are rocks left. Tap the board for end scores. Score and go first next end. A blank keeps the hammer.",
                ),
                (
                    "Free guard",
                    "For the selected opening shots you cannot remove opposing guards. No-tick also keeps center guards touching the center line.",
                ),
            ]
        } else {
            [
                (
                    "01  Aim in House view",
                    "Tap or drag on the ice to place your broom. Aim to finish closer to the middle of the target than your opponent.",
                ),
                (
                    "02  Switch to Shot",
                    "Tap the arrow to set curl. Pull back and release. Try 30% for a high guard, 69% for a draw or 80% for the backline.",
                ),
                (
                    "03  Sweep",
                    "Sweep straight for distance. Diagonals add less distance and steer the rock. Sweep up-right for right curl or up-left for left curl.",
                ),
            ]
        };
        let h = if self.h < 510. { 386. } else { 490. };
        let [x, y, w, _] = self.shade(h, 530.);
        self.left(
            [x, y + 11., w - 50., 38.],
            if rules { "Match rules" } else { "How to play" },
            24.,
            INK,
        );
        self.button(
            [x + w - 39., y + 10., 39., 39.],
            Action::Close,
            "X",
            ICE,
            SEA,
            16.,
        );
        let line = (h - 124.) / 3.;
        for (i, (heading, body)) in topics.into_iter().enumerate() {
            let top = y + 56. + line * i as f32;
            self.left([x, top, w, 23.], heading, 16., BLUE);
            self.commands.spawn((
                Node {
                    position_type: PositionType::Absolute,
                    left: px(x),
                    top: px(top + 25.),
                    width: px(w),
                    ..default()
                },
                Text::new(body),
                TextFont::from_font_size(if w < 340. { 12. } else { 14. }),
                TextColor(INK),
                Pickable::IGNORE,
                ChildOf(self.parent),
            ));
        }
        self.button(
            [x, y + h - 62., w * 0.46, 44.],
            Action::Show(Dialog::Guide(!rules)),
            if rules { "< Playing" } else { "Rules >" },
            ICE,
            BLUE,
            15.,
        );
        self.primary(
            [x + w * 0.5, y + h - 62., w * 0.5, 44.],
            Action::Close,
            "Got it",
        );
    }

    fn results(&mut self, state: &State) {
        let [x, y, w, _] = self.shade(332., 414.);
        self.house(x + w * 0.5, y + 37., 38.);
        self.text([x, y + 65., w, 21.], "FINAL SCORE", 14., BLUE);
        let title = match state.game.winner {
            Some(i) if i == state.seat => "You win!".to_string(),
            Some(i) => format!("{} wins!", player(state, i, 13)),
            None => "Game over".to_string(),
        };
        self.text(
            [x, y + 92., w, 38.],
            title,
            if w < 335. { 22. } else { 26. },
            INK,
        );
        self.teams(state, x, y + 133., w);
        if let Some(reason) = &state.reason {
            self.text([x, y + 217., w, 25.], reason, 14., MUTED);
        }
        self.primary([x, y + 259., w, 49.], Action::Leave, "Back to lobby");
    }

    fn preparing(&mut self, state: &State, load: RinkLoad, alert: Option<String>) {
        let invite = !state.game.practice && state.names[1].is_none();
        let [x, y, w, _] = self.shade(366., 414.);
        let (_, name, image) = self.art.venues.iter().find(|v| v.0 == state.map).unwrap();
        self.thumbnail([x, y + 16., w, 151.], image, 12.);
        self.left([x + 15., y + 118., w - 30., 40.], *name, 25., WHITE);
        let (status, fraction) = match load {
            RinkLoad::Failed => ("Could not load rink", 0.),
            RinkLoad::Loading(done, total) => ("Loading rink", done as f32 / total.max(1) as f32),
            RinkLoad::Ready if invite => ("Invite a player", 1.),
            RinkLoad::Ready if state.game.practice => ("Starting practice", 1.),
            RinkLoad::Ready => ("Waiting for opponent", 1.),
        };
        let label = if load == RinkLoad::Failed { RED } else { NAVY };
        self.left([x, y + 176., w, 34.], status, 18., label);
        if let RinkLoad::Loading(done, total) = load
            && total > 0
        {
            self.text(
                [x + w - 79., y + 176., 79., 34.],
                format!("{done} / {total}"),
                14.,
                MUTED,
            );
        }
        self.rect([x, y + 214., w, 5.], 2.5, ICE);
        if fraction > 0. {
            self.rect([x, y + 214., w * fraction, 5.], 2.5, BLUE);
        }
        let area = [x, y + 235., w, 52.];
        if load == RinkLoad::Failed {
            self.primary(area, Action::RetryRink, "Retry loading");
        } else if invite {
            self.button(area, Action::Copy, "", ICE, BLUE, 16.);
            self.text([x, area[1], w * 0.56, area[3]], &state.code, 28., NAVY);
            self.text(
                [x + w * 0.56, area[1], w * 0.44, area[3]],
                "Copy code",
                15.,
                BLUE,
            );
        } else if let Some(message) = alert {
            self.text(area, message, 12., rgb(0xb72e3e));
        } else {
            let hint = if state.game.practice {
                "Practice starts when the ice is ready."
            } else if state.started {
                "Rejoining the match."
            } else {
                "Play starts when both teams are ready."
            };
            self.text(area, hint, 13., MUTED);
        }
        self.button(
            [x, y + 301., w, 48.],
            Action::Leave,
            "Leave room",
            SNOW,
            MUTED,
            15.,
        );
    }

    fn teams(&mut self, state: &State, x: f32, y: f32, width: f32) {
        let game = &state.game;
        for (team, color) in [RED, BLUE].into_iter().enumerate() {
            let top = y + 40. * team as f32;
            let active = game.turn == team && !finished(state);
            if active {
                self.rect([x, top, width, 40.], 6., color.with_alpha(0.09));
            }
            self.rect([x + 5., top + 6., 5., 28.], 3., color);
            let name_width = width - 82.;
            let suffix = if team == state.seat { " (you)" } else { "" };
            let limit = ((name_width / 8.4) as usize).saturating_sub(suffix.len());
            self.left(
                [x + 17., top + 2., name_width, 20.],
                format!("{}{}", player(state, team, limit), suffix),
                14.,
                NAVY,
            );
            let left = if game.scores.len() >= game.end {
                0
            } else {
                remaining(state.rocks, game.shot, game.moving, team == game.hammer)
            };
            for slot in 0..state.rocks {
                let fill = if slot < left { color } else { rgb(0xd4dce7) };
                self.rect(
                    [x + 17. + 13. * f32::from(slot), top + 24., 10., 10.],
                    5.,
                    fill,
                );
            }
            if team == game.hammer {
                self.image([x + width - 60., top + 10., 20., 20.], &self.art.hammer);
            }
            let score: u32 = game
                .scores
                .iter()
                .map(|points| u32::from(points[team]))
                .sum();
            self.text(
                [x + width - 39., top, 39., 40.],
                score.to_string(),
                24.,
                NAVY,
            );
        }
    }

    fn shot_clock(&mut self, state: &State, area: Area) {
        if state.game.moving {
            self.text(area, "LIVE", 17., MINT);
        } else {
            let seconds = state.clock;
            let id = self.text(
                area,
                format!("{}:{:02}", seconds / 60, seconds % 60),
                19.,
                if seconds <= 10 { rgb(0xff7681) } else { MINT },
            );
            self.commands.entity(id).insert(Clock);
        }
    }

    // During delivery the sky and far house share the central sightline.
    // Keep every score and remaining stone in a narrow, expandable board.
    fn delivery_board(&mut self, state: &State, edge: f32) {
        let w = (self.w * 0.36).clamp(122., 178.);
        let g = &state.game;
        let board = self.panel([edge, edge, w, 106.], 12., WHITE);
        self.commands.entity(board).insert(Action::Scores);
        for (team, color) in [RED, BLUE].into_iter().enumerate() {
            let top = edge + 3. + team as f32 * 35.;
            if team == g.turn {
                self.rect([edge + 3., top, w - 6., 35.], 8., color.with_alpha(0.09));
            }
            self.rect([edge + 6., top + 4., 4., 27.], 2., color);
            let name = if team == state.seat {
                "You".to_owned()
            } else {
                player(state, team, ((w - 64.) / 7.3) as usize)
            };
            self.left([edge + 14., top + 1., w - 61., 19.], name, 12., NAVY);
            if team == g.hammer {
                self.image([edge + w - 48., top + 4., 14., 14.], &self.art.hammer);
            }
            let left = remaining(state.rocks, g.shot, g.moving, team == g.hammer);
            for slot in 0..state.rocks {
                let fill = if slot < left { color } else { rgb(0xd4dce7) };
                self.rect(
                    [edge + 14. + 10. * f32::from(slot), top + 22., 7., 7.],
                    3.5,
                    fill,
                );
            }
            let score: u32 = g.scores.iter().map(|points| u32::from(points[team])).sum();
            self.text(
                [edge + w - 34., top, 32., 35.],
                score.to_string(),
                18.,
                NAVY,
            );
        }
        self.rect([edge, edge + 74., w, 32.], 10., NAVY);
        self.rect([edge, edge + 74., w, 10.], 0., NAVY);
        self.text(
            [edge, edge + 74., w - 56., 32.],
            format!("END {}/{}", g.end, state.ends),
            11.,
            WHITE,
        );
        self.shot_clock(state, [edge + w - 58., edge + 74., 56., 32.]);
        let mine = state.my_turn();
        let badge = [edge, edge + 111., w, 28.];
        self.rect(badge, 9., if mine { MINT } else { NAVY });
        self.text(
            badge,
            match (mine, g.moving) {
                (false, _) => "SPECTATING",
                (true, true) => "YOUR STONE",
                (true, false) => "YOUR THROW",
            },
            13.,
            if mine { NAVY } else { WHITE },
        );
    }

    fn board(&mut self, state: &State, edge: f32, expanded: bool) {
        let g = &state.game;
        let w = (self.w - edge * 2. - 54.).min(314.);
        let h = if expanded { 170. } else { 88. };
        let board = self.panel([edge, edge, w, h], 12., WHITE);
        self.commands.entity(board).insert(Action::Scores);
        self.teams(state, edge + 4., edge + 4., w - 80.);
        let side = edge + w - 72.;
        self.rect([side, edge, 72., 88.], 12., NAVY);
        self.rect([side, edge, 14., 88.], 0., NAVY);
        self.text(
            [side, edge + 9., 72., 20.],
            format!("END {}/{}", g.end, state.ends),
            12.,
            WHITE,
        );
        self.shot_clock(state, [side, edge + 30., 72., 26.]);
        self.text(
            [side, edge + 59., 72., 19.],
            if expanded { "Hide -" } else { "Ends +" },
            12.,
            rgb(0xb5d3ff),
        );
        if expanded {
            self.rect([edge + 8., edge + 88., w - 16., 1.], 1., rgb(0xd7e3f1));
            let columns = usize::from(state.ends).max(g.end).max(g.scores.len());
            let start = columns.saturating_sub(10);
            let cell = (w - 58.) / (columns - start).max(1) as f32;
            for (row, label) in ["End", "Red", "Blue"].into_iter().enumerate() {
                let y = edge + 93. + row as f32 * 24.;
                let color = [MUTED, RED, BLUE][row];
                self.left([edge + 12., y, 43., 24.], label, 13., color);
                for n in start..columns {
                    let a = [edge + 48. + (n - start) as f32 * cell, y, cell, 24.];
                    let num = if row == 0 {
                        (n + 1).to_string()
                    } else {
                        g.scores
                            .get(n)
                            .map_or_else(|| "-".to_owned(), |s| s[row - 1].to_string())
                    };
                    if n + 1 == g.end {
                        self.rect(a, 4., ICE);
                    }
                    self.text(a, num, 13., color);
                }
            }
        }
    }

    fn practice_colors(&mut self, state: &State, [x, y, width, height]: Area) {
        let button = width * 0.5;
        for (team, title) in ["Red", "Blue"].into_iter().enumerate() {
            let selected = state.game.turn == team;
            let color = [RED, BLUE][team];
            self.button(
                [x + button * team as f32, y, button - 2., height],
                Action::Color(team as u8),
                title,
                if selected { color } else { ICE },
                if selected { WHITE } else { color },
                if button < 60. { 13. } else { 15. },
            );
        }
    }

    fn practice(&mut self, state: &State, session: &Session, edge: f32) {
        let game = &state.game;
        let width = (self.w - 2. * edge - 54.).min(PRACTICE_WIDTH);
        let show_hint = self.h >= 560. && !game.moving;
        let height = if show_hint { 78. } else { 50. };
        self.panel([edge, edge, width, height], 12., WHITE);
        let row = edge + 4.;
        if game.moving {
            self.text(
                [edge, row, width, 42.],
                if game.turn == 0 {
                    "Practice  /  Red in play"
                } else {
                    "Practice  /  Blue in play"
                },
                16.,
                [RED, BLUE][game.turn],
            );
            return;
        }
        let hint = if session.shot {
            self.text([edge, row, 78., 42.], "Throw", 15., INK);
            self.practice_colors(state, [edge + 78., row, width - 86., 42.]);
            if state.available(game.turn) {
                "Choose a color, then pull back and release."
            } else {
                "Color full. Remove a rock or switch colors."
            }
        } else {
            let button = (width - 6.) / 4.;
            for (index, (tool, title, ink)) in [
                (HouseTool::Aim, "Aim", NAVY),
                (HouseTool::Add(0), "+ Red", RED),
                (HouseTool::Add(1), "+ Blue", BLUE),
                (HouseTool::Remove, "Remove", NAVY),
            ]
            .into_iter()
            .enumerate()
            {
                let selected = tool == session.tool;
                self.button(
                    [edge + 4. + button * index as f32, row, button - 2., 42.],
                    Action::Tool(tool),
                    title,
                    if selected { ink } else { ICE },
                    if selected { WHITE } else { ink },
                    if width < 300. { 12. } else { 14. },
                );
            }
            match session.tool {
                HouseTool::Aim => "Drag a rock to move it. Tap empty ice to aim.",
                HouseTool::Add(team) if !state.available(team as usize) => {
                    "Eight on the ice. Remove one to add more."
                }
                HouseTool::Add(_) => "Tap empty ice to add a rock. Drag to move.",
                HouseTool::Remove => "Tap a rock to remove it. Select Aim to finish.",
            }
        };
        if show_hint {
            self.text(
                [edge, edge + 48., width, 26.],
                hint,
                if width < 300. { 10. } else { 12. },
                MUTED,
            );
        } else if session.shot && !state.available(game.turn) {
            self.banner(hint, false, true, false);
        }
    }

    fn menu_button(&mut self, edge: f32) {
        let menu = self.w - edge - 46.;
        self.panel([menu, edge, 46., 46.], 12., WHITE);
        self.button(
            [menu, edge, 46., 46.],
            Action::Show(Dialog::Options),
            "",
            WHITE,
            INK,
            18.,
        );
        for dy in [15., 22., 29.] {
            self.rect([menu + 13., edge + dy, 20., 2.5], 1.25, INK);
        }
    }

    fn hud(&mut self, state: &State, session: &Session, menu: &Menu) {
        let g = &state.game;
        let small = self.w < 740.;
        let edge = if small || self.h < 500. { 8. } else { 16. };
        self.menu_button(edge);
        let docked = g.practice && compact_delivery(self.w, self.h, edge);
        let dock_colors = docked && session.shot && !g.moving;
        if g.practice {
            if docked && g.moving {
                // A non-interactive label leaves the whole rink available for sweeping.
                if !menu.debug {
                    let left = (self.w - 180.) * 0.5;
                    let top = self.h - edge - 32.;
                    let area = [left, top, 180., 32.];
                    self.rect(area, 12., NAVY.with_alpha(0.88));
                    self.rect([left + 11., top + 11., 10., 10.], 5., [RED, BLUE][g.turn]);
                    self.text(
                        [left + 20., top, 160., 32.],
                        if g.turn == 0 {
                            "Practice / Red"
                        } else {
                            "Practice / Blue"
                        },
                        14.,
                        WHITE,
                    );
                }
            } else if !dock_colors {
                self.practice(state, session, edge);
            }
        } else if !menu.expanded
            && (session.shot || g.moving)
            && compact_delivery(self.w, self.h, edge)
        {
            self.delivery_board(state, edge);
        } else {
            self.board(state, edge, menu.expanded);
            let y = edge + if menu.expanded { 176. } else { 94. };
            let mine = state.my_turn();
            let width = if mine {
                142.
            } else {
                268_f32.min(self.w - edge * 2.)
            };
            self.rect([edge, y, width, 34.], 10., if mine { MINT } else { NAVY });
            self.rect([edge + 12., y + 11., 12., 12.], 6., [RED, BLUE][g.turn]);
            let role = [edge + 32., y, 104., 34.];
            if mine {
                self.left(
                    role,
                    if g.moving { "YOUR STONE" } else { "YOUR THROW" },
                    14.,
                    NAVY,
                );
            } else {
                self.left(role, "SPECTATING", 14., WHITE);
                self.left(
                    [edge + 130., y, width - 138., 34.],
                    player(state, g.turn, 14),
                    14.,
                    MINT,
                );
            }
        }
        if menu.debug && g.moving {
            let panel = self.rect(
                [edge, self.h - edge - 78., 270., 78.],
                12.,
                NAVY.with_alpha(0.94),
            );
            let text = self.label(panel, "", 13., MINT);
            self.commands.entity(text).insert(Readout);
        }
        if g.moving {
            return;
        }
        let mine = state.my_turn();
        let width = 280.;
        let left = if small {
            (self.w - width) * 0.5
        } else {
            self.w - edge - width
        };
        let top = self.h - edge - 52.;
        self.panel([left, top, width, 52.], 14., WHITE);
        if dock_colors {
            // Keep the skyline clear and leave the view buttons in the same
            // place when switching between the overhead and delivery cameras.
            self.practice_colors(state, [left + 4., top + 4., 108., 44.]);
            self.rect([left + 113., top + 12., 1., 28.], 0., ICE);
            let available = state.available(g.turn);
            if self.h >= 560. || !available {
                let prompt = self.rect([left, top - 34., width, 28.], 10., NAVY.with_alpha(0.86));
                self.label(
                    prompt,
                    if available {
                        "Practice  /  Pull back to throw"
                    } else {
                        "Color full. Switch or remove a rock."
                    },
                    12.,
                    WHITE,
                );
                self.commands
                    .entity(prompt)
                    .insert(crate::input::ShotPrompt);
            }
        } else {
            self.rect([left + 12., top + 21., 10., 10.], 5., [RED, BLUE][g.turn]);
            self.left(
                [left + 29., top, 90., 52.],
                if g.practice {
                    "Practice"
                } else if mine {
                    "Your turn"
                } else {
                    "Watching"
                },
                14.,
                NAVY,
            );
        }
        for (index, label) in ["House", "Shot"].into_iter().enumerate() {
            let selected = session.shot == (index == 1);
            self.button(
                [left + 116. + index as f32 * 80., top + 4., 80., 44.],
                Action::View(index == 1),
                label,
                if selected { NAVY } else { WHITE },
                if selected { WHITE } else { INK },
                15.,
            );
        }
        if mine && session.shot && state.available(g.turn) {
            let origin = crate::input::shot_origin(Vec2::new(self.w, self.h));
            let area = [origin.x - 44., origin.y.round() - 75., 88., 42.];
            // Keep the full touch target around the smaller visual control.
            let button = self.rect(area, 21., Color::NONE);
            self.hit(button, Action::Spin, Color::NONE);
            let y = area[1] + 6.;
            let pill = self.rect([origin.x - 33., y, 66., 30.], 15., WHITE.with_alpha(0.75));
            let symbol = self.image([origin.x - 25., y + 6., 18., 18.], &self.art.spin);
            if !session.clockwise {
                self.commands
                    .entity(symbol)
                    .insert(UiTransform::from_scale(Vec2::new(-1., 1.)));
            }
            let label = if session.clockwise { "CW" } else { "CCW" };
            let text = self.text([origin.x - 6., y, 33., 30.], label, 13., NAVY);
            for entity in [button, pill, symbol, text] {
                self.commands
                    .entity(entity)
                    .insert(crate::input::ShotPrompt);
            }
        }
    }

    fn banner(&mut self, text: &str, alert: bool, playing: bool, expanded: bool) {
        let width = (text.chars().count() as f32 * 8.6 + 32.).min(self.w - 18.);
        let x = (self.w - width) * 0.5;
        let y = if playing && x < 373. {
            if expanded { 235. } else { 152. }
        } else {
            14.
        };
        let size = ((width - 22.) / (0.6 * text.chars().count() as f32)).min(14.);
        self.rect(
            [x, y, width, 40.],
            12.,
            if alert { rgb(0x9d2a42) } else { INK },
        );
        self.text([x, y, width, 40.], text, size, WHITE);
    }
}

fn remaining(rocks: u8, shot: u8, moving: bool, hammer: bool) -> u8 {
    let thrown = shot + u8::from(moving);
    rocks.saturating_sub((thrown + u8::from(!hammer)) / 2)
}

fn player(s: &State, i: usize, limit: usize) -> String {
    let name = s.names[i].as_deref().unwrap_or(["Red", "Blue"][i]);
    if name.chars().count() <= limit {
        name.to_owned()
    } else {
        format!(
            "{}..",
            name.chars()
                .take(limit.saturating_sub(2))
                .collect::<String>()
        )
    }
}

fn connection(s: &State, connected: bool) -> Option<String> {
    if !connected {
        return Some("Connection lost. Reconnecting...".into());
    }
    (0..2)
        .find(|&i| s.names[i].is_some() && !s.online[i])
        .map(|i| {
            let who = if i == s.seat {
                "You".to_owned()
            } else {
                player(s, i, 10)
            };
            format!("{} offline / {}s to reconnect", who, s.grace[i])
        })
}

#[derive(PartialEq)]
struct ViewKey {
    size: Vec2,
    connected: bool,
    rink: RinkLoad,
    shot: bool,
    clockwise: bool,
    tool: HouseTool,
    notice: String,
    room: Option<RoomView>,
}

#[derive(PartialEq)]
struct RoomView {
    revision: u64,
    turn: usize,
    stone_count: usize,
    started: bool,
    joined: bool,
    moving: bool,
    tuning: Tuning,
    winner: Option<usize>,
    online: [bool; 2],
    grace: [u32; 2],
}

fn render(
    mut commands: Commands,
    window: Single<&Window>,
    session: Res<Session>,
    menu: Res<Menu>,
    art: Res<Art>,
    mut last: Local<Option<ViewKey>>,
    roots: Query<Entity, With<Root>>,
) {
    let state = session.state.as_ref();
    let size = window.size();
    if size.min_element() < 1. {
        return;
    }
    let key = ViewKey {
        size,
        connected: session.connected,
        rink: session.rink,
        shot: session.shot,
        clockwise: session.clockwise,
        tool: session.tool,
        notice: session.notice.clone(),
        room: state.map(|state| RoomView {
            revision: state.revision,
            turn: state.game.turn,
            stone_count: state.game.stones.len(),
            started: state.started,
            joined: state.names[1].is_some(),
            moving: state.game.moving,
            tuning: state.game.tuning,
            winner: state.game.winner,
            online: state.online,
            grace: state.grace,
        }),
    };
    if !menu.is_changed() && last.as_ref() == Some(&key) {
        return;
    }
    *last = Some(key);
    for id in &roots {
        commands.entity(id).despawn();
    }
    let landscape = size.x / size.y > 1.3;
    let (min_width, min_height) = if state.is_some() {
        (336., 390.)
    } else if landscape {
        (630., 390.)
    } else {
        (336., 520.)
    };
    let scale = (size.x / min_width).min(size.y / min_height).min(1.);
    let (w, h) = (size.x / scale, size.y / scale);
    let root = commands
        .spawn((
            Root,
            GlobalZIndex(10),
            at([
                (window.width() - w) * 0.5,
                (window.height() - h) * 0.5,
                w,
                h,
            ]),
            UiTransform::from_scale(Vec2::splat(scale)),
            Pickable::IGNORE,
        ))
        .id();
    let mut ui = Ui {
        commands: &mut commands,
        parent: root,
        w,
        h,
        art: &art,
    };
    let mut playing = false;
    let mut alert = None;
    if let Some(s) = state {
        if finished(s) {
            ui.results(s);
        } else if !s.started || !session.loaded() {
            ui.preparing(s, session.rink, connection(s, session.connected));
        } else {
            playing = true;
            ui.hud(s, &session, &menu);
            alert = connection(s, session.connected);
        }
    } else {
        let bg = ui.rect([0., 0., w, h], 0., rgb(0xc1e5fc));
        ui.commands
            .entity(bg)
            .insert((Pickable::default(), Action::Blur));
        ui.lobby(&menu, session.connected);
    }
    match menu.dialog {
        Dialog::Guide(rules) => ui.guide(rules),
        Dialog::Options => {
            if let Some(s) = state {
                ui.options(s)
            }
        }
        Dialog::Physics => {
            if let Some(state) = state {
                ui.physics(state, &menu);
            }
        }
        Dialog::Confirm => ui.confirm(),
        Dialog::Keys => ui.keyboard(&menu),
        Dialog::Venues => ui.venues(menu.map),
        Dialog::None => (),
    }
    if let Some(message) = alert {
        ui.banner(&message, true, true, menu.expanded);
    } else if !menu.message.is_empty() {
        ui.banner(menu.message, false, playing, menu.expanded);
    } else if !session.notice.is_empty() {
        ui.banner(&session.notice, false, playing, menu.expanded);
    }
}

#[derive(Resource)]
struct Art {
    venues: [(Map, &'static str, Handle<Image>); Map::VENUES.len()],
    sky: Handle<Image>,
    spin: Handle<Image>,
    hammer: Handle<Image>,
}

fn artwork(mut commands: Commands, assets: Res<AssetServer>, mut images: ResMut<Assets<Image>>) {
    let mut paint = |w: u32, h: u32, draw: fn(f32, f32) -> u32| {
        let mut data = Vec::with_capacity((w * h * 4) as usize);
        for y in 0..h {
            for x in 0..w {
                let color = draw((x as f32 + 0.5) / w as f32, (y as f32 + 0.5) / h as f32);
                data.extend_from_slice(&[
                    (color >> 16) as u8,
                    (color >> 8) as u8,
                    color as u8,
                    if color == 0 { 0 } else { 255 },
                ]);
            }
        }
        images.add(Image::new(
            Extent3d {
                width: w,
                height: h,
                depth_or_array_layers: 1,
            },
            TextureDimension::D2,
            data,
            TextureFormat::Rgba8UnormSrgb,
            default(),
        ))
    };
    commands.insert_resource(Art {
        venues: Map::VENUES.map(|(map, name)| {
            (
                map,
                name,
                assets.load(format!("venues/{}.png", name.to_lowercase())),
            )
        }),
        sky: paint(1200, 820, sky),
        spin: paint(96, 96, spin),
        hammer: paint(60, 60, hammer),
    });
}

fn blend(a: u32, b: u32, f: f32) -> u32 {
    let f = (f.clamp(0., 1.) * 256.) as u32;
    let channel = |i: u32| ((((a >> i) & 255) * (256 - f) + ((b >> i) & 255) * f) >> 8) << i;
    channel(16) | channel(8) | channel(0)
}

fn mountain(x: f32, y: f32) -> u32 {
    let mut c = 0;
    for (peak, top) in [
        (-0.05, 0.29),
        (0.16, 0.16),
        (0.37, 0.36),
        (0.61, 0.25),
        (0.81, 0.08),
        (1.03, 0.3),
    ] {
        let u = x - peak;
        let v = y - top;
        if v < u.abs() * 1.6 {
            continue;
        }
        c = if v + u * 0.32 < 0.21 + 0.052 * (u * 88.).sin() && v < 0.31 {
            0xf9fdff
        } else if u < v * 0.12 {
            0x89c4ea
        } else {
            0x68a4d4
        };
    }
    c
}

fn fir(x: f32, y: f32) -> bool {
    let tree = x.floor();
    let x = (x.fract() - 0.5).abs();
    let h = 0.34 + 0.13 * ((tree * 7. + 2.) % 5.);
    let d = (y + h) / h;
    (0.0..=1.1).contains(&d)
        && (x < 0.05 || x < (0.54 * d - 0.13 * (d * 3.).floor() + 0.12 * (d * 3.).fract()) * h)
}

fn sky(x: f32, y: f32) -> u32 {
    let mut c = blend(0x8dc9f7, 0xedfcff, y * 1.66);
    if y > 0.32 {
        let ridge = mountain(x, (y - 0.33) * 3.1);
        if ridge != 0 {
            c = blend(ridge, 0xd4f2ff, 0.49);
        }
        if y > 0.55 + (x * 19.).sin() * 0.023 + x * 0.03 {
            c = 0x99ceef;
        }
        if y > 0.6 + (x * 13. + 0.2).sin() * 0.019 {
            c = 0x84bce3;
        }
        if fir(67. * x, (y - 0.652) * 10.) {
            c = 0x639ecf;
        }
        if fir(43. * x + 7., (y - 0.67) * 7.5) {
            c = 0x4b89c1;
        }
    }
    if y > 0.65 + 0.014 * (x * 12.).sin() {
        c = 0xf5fdff;
    }
    if y > 0.68 + 0.008 * (x * 15.).sin() {
        c = blend(0xb9dff6, 0xe5f6ff, (y - 0.68) * 3.3);
        let z = y * 47. + 0.1 * x;
        if z.fract() < 0.12 && (x * 4. + z.floor() * 1.37).fract() < 0.47 {
            c = blend(c, 0xffffff, 0.42);
        }
    } else if y < 0.57 {
        let row = (y * 17.).floor();
        let q = (x * 11. + row * 1.33).floor();
        let d = ((x * 11. + row * 1.33).fract() - 0.5).abs();
        let r = ((y * 17.).fract() - 0.52 - 0.36 * (q * 2.12 + row).sin()).abs();
        if (q * 3. + row * 11.) % 5. == 0. && d * 2. + r < 0.04 {
            c = 0xffffff;
        }
    }
    c
}

fn hammer(x: f32, y: f32) -> u32 {
    let across = (x + y - 1.).abs();
    let along = x - y;
    let handle = across < 0.13 && (-0.77..0.44).contains(&along);
    let head = across < 0.5 && (0.29..0.66).contains(&along);
    if handle || head { 0x091e41 } else { 0 }
}

fn spin(x: f32, y: f32) -> u32 {
    let r = (x - 0.5).powi(2) + (y - 0.5).powi(2);
    let ring = (0.086..0.184).contains(&r) && (x < 0.56 || y > 0.6 || y < x * -0.7 + 0.82);
    let arrow = y < 0.47 && y > 0.38 - (x - 0.57) * 0.85 && x < 0.99;
    if ring || arrow { 0x0f418e } else { 0 }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn delivery_panels_leave_room_for_the_skyline() {
        for (w, h) in [
            (336., 568.),
            (390., 780.),
            (739., 620.),
            (740., 620.),
            (900., 1280.),
        ] {
            assert!(compact_delivery(w, h, 16.));
        }
        assert!(!compact_delivery(1100., 780., 16.));
        assert!(!compact_delivery(1920., 600., 16.));
    }

    #[test]
    fn remaining_counts_deliveries_not_stones_on_ice() {
        for rocks in 2..=8 {
            let mut left = [rocks, rocks];
            for shot in 0..rocks * 2 {
                let counts =
                    |moving| [false, true].map(|hammer| remaining(rocks, shot, moving, hammer));
                assert_eq!(counts(false), left);
                left[usize::from(shot % 2)] -= 1;
                assert_eq!(counts(true), left);
            }
            assert_eq!(left, [0, 0]);
        }
    }

    #[test]
    fn physics_controls_reach_valid_limits_and_reset() {
        let mut menu = Menu::default();
        let mut session = Session::default();
        for delta in [-1, 1] {
            for index in 0..4 {
                for _ in 0..60 {
                    menu.activate(Action::Adjust(index, delta), false, &mut session, 0.);
                    assert!(menu.draft.valid());
                }
            }
            let draft = menu.draft;
            let values = [draft.drag, draft.curl, draft.carry, draft.steering];
            assert_eq!(
                values,
                if delta < 0 {
                    [0.15, 0., 0., 0.]
                } else {
                    [0.6, 0.3, 0.5, 1.]
                }
            );
        }
        menu.activate(Action::ResetPhysics, false, &mut session, 0.);
        assert_eq!(menu.draft, Tuning::default());
    }
}
