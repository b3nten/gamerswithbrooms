use crate::{
    HouseTool, Session, copy_code, leave,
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
    Tool(HouseTool),
    Color(u8),
    ClearIce,
    Edit(Field),
    Keyboard(Field),
    Step(usize, i8),
    Tick,
    Submit,
    Copy,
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
        let wide = w >= 810.;
        let short = h < 520. && w >= 620.;
        let margin = if wide {
            ((w - 1220.) * 0.5).max(w * 0.045)
        } else {
            14.
        };
        let top = if wide && !short { 26. } else { 12. };
        self.image([0., 0., w, h], &self.art.sky);
        self.house(margin + 16., top + 20., 32.);
        if w >= 480. {
            self.left(
                [margin + 43., top, 200., 40.],
                "CURLING  /  SOLO + 1V1",
                15.,
                INK,
            );
        } else {
            self.left([margin + 42., top, 52., 40.], "PLAY", 14., INK);
        }
        self.rect(
            [w - margin - 224., top + 16., 9., 9.],
            5.,
            if online { rgb(0x069965) } else { rgb(0xf49435) },
        );
        self.left(
            [w - margin - 207., top, 68., 40.],
            if online { "Online" } else { "Offline" },
            14.,
            INK,
        );
        self.button(
            [w - margin - 132., top, 132., 40.],
            Action::Show(Dialog::Guide(false)),
            "How to play ?",
            WHITE,
            INK,
            14.,
        );
        let card_w = if short {
            (w - 24.).min(820.)
        } else if wide {
            (w * 0.43).clamp(388., 452.)
        } else {
            (w - 24.).min(436.)
        };
        let card_h = if short { 286. } else { 386. };
        let card_x = if wide && !short {
            w - margin - card_w
        } else {
            (w - card_w) / 2.
        };
        let centered = (h - card_h) * 0.5;
        let card_y = if wide || short {
            centered + 26.
        } else {
            (h - card_h - 18.).min(centered + 114.)
        };
        if !short {
            let center = if wide {
                (margin + card_x) * 0.5
            } else {
                w * 0.5
            };
            let room = if wide { card_x - margin - 40. } else { w - 42. };
            let space = card_y - top - 50.;
            if wide {
                let size = room.min((h - 120.) * 1.05).min(660.);
                let y = (h - size * 0.92) * 0.5 + 30.;
                self.image(
                    [center - size * 0.5, y + size * 0.24, size, size * 0.68],
                    &self.art.rock,
                );
                self.image([center - size * 0.5, y, size, size * 0.29], &self.art.logo);
            } else if space > 50. {
                let size = space.min(room);
                let cy = top + 46. + space * 0.5;
                if space > 115. {
                    let sw = (size * 1.5).min(room);
                    self.image(
                        [center - size * 0.5, cy - size * 0.155, size, size * 0.68],
                        &self.art.rock,
                    );
                    self.image(
                        [center - sw * 0.5, cy - size * 0.465, sw, sw * 0.29],
                        &self.art.logo,
                    );
                } else {
                    let lw = room.min(space * 3.3);
                    self.image(
                        [center - lw * 0.5, cy - lw * 0.145, lw, lw * 0.29],
                        &self.art.logo,
                    );
                }
            }
        }
        self.panel([card_x, card_y, card_w, card_h], 22., WHITE);
        let pad = if short || card_w < 390. { 16. } else { 24. };
        let x = card_x + pad;
        let y = card_y + if short { 16. } else { 22. };
        let span = card_w - 2. * pad;
        let go = card_y + card_h - if short { 69. } else { 75. };
        self.tabs(x, y, span, menu.mode);
        if menu.mode == Mode::Practice {
            let center = (y + 50. + go) * 0.5;
            let diameter = if short { 36. } else { 60. };
            self.house(x + span * 0.5, center - 34., diameter);
            let info = center + if short { -6. } else { 12. };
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
            let name_y = y + if short { 88. } else { 62. };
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
                self.rules(right, y + if short { 65. } else { 150. }, width, menu);
            }
        }
        self.primary(
            [x, go, span, 50.],
            Action::Submit,
            match menu.mode {
                Mode::Join => "Join game  >",
                Mode::Create => "Create game  >",
                Mode::Practice => "Start practice  >",
            },
        );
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
                    "Tap the arrow above the rock to choose clockwise (CW) or counterclockwise (CCW). Pull back and release. Try 80% power for a draw.",
                ),
                (
                    "03  Sweep",
                    "Swipe back and forth quickly. Straight strokes add distance. Up-right diagonals add right curl, up-left adds left curl.",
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

    fn overlay(&mut self, state: &State, loaded: bool, alert: Option<String>) {
        let end = finished(state);
        let invite = !end && !state.game.practice && state.names[1].is_none();
        let [x, y, w, _] = self.shade(332., 414.);
        let phase = if end {
            "FINAL SCORE"
        } else if invite {
            "ROOM CREATED"
        } else {
            "GETTING READY"
        };
        self.house(x + w * 0.5, y + 37., 38.);
        self.text([x, y + 65., w, 21.], phase, 14., BLUE);
        let title = if end {
            match state.game.winner {
                Some(i) if i == state.seat => "You win!".to_string(),
                Some(i) => format!("{} wins!", player(state, i, 13)),
                None => "Game over".to_string(),
            }
        } else if invite {
            "Invite a player".into()
        } else if loaded && !state.game.practice {
            "Waiting for opponent".into()
        } else {
            "Loading rink...".into()
        };
        self.text(
            [x, y + 92., w, 38.],
            title,
            if w < 335. { 22. } else { 26. },
            INK,
        );
        if end {
            self.teams(state, x, y + 133., w);
            if let Some(reason) = &state.reason {
                self.text([x, y + 217., w, 25.], reason, 14., MUTED);
            }
        } else if let Some(message) = alert {
            self.text([x, y + 139., w, 34.], message, 12., rgb(0xb72e3e));
        } else if invite {
            self.text(
                [x, y + 139., w, 34.],
                "Share this code with your opponent.",
                13.,
                MUTED,
            );
        } else if state.game.practice {
            self.text(
                [x, y + 152., w, 26.],
                "Preparing your practice ice.",
                14.,
                MUTED,
            );
        } else {
            self.text(
                [x, y + 152., w, 26.],
                if loaded {
                    "Your rink is ready."
                } else {
                    "Preparing the ice for both teams."
                },
                14.,
                MUTED,
            );
            self.text(
                [x, y + 185., w, 26.],
                "Play starts when both players load.",
                13.,
                MUTED,
            );
        }
        if invite {
            self.button([x, y + 185., w, 60.], Action::Copy, "", ICE, BLUE, 16.);
            self.text([x, y + 185., w * 0.56, 60.], &state.code, 29., NAVY);
            self.text(
                [x + w * 0.56, y + 185., w * 0.44, 60.],
                "Copy code",
                15.,
                BLUE,
            );
        }
        if end {
            self.primary([x, y + 259., w, 49.], Action::Leave, "Back to lobby");
        } else {
            self.button(
                [x, y + 259., w, 49.],
                Action::Leave,
                "Leave room",
                SNOW,
                MUTED,
                15.,
            );
        }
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
        if g.moving {
            self.text([side, edge + 30., 72., 26.], "LIVE", 17., MINT);
        } else {
            let seconds = state.clock;
            let id = self.text(
                [side, edge + 30., 72., 26.],
                format!("{}:{:02}", seconds / 60, seconds % 60),
                19.,
                if seconds <= 10 { rgb(0xff7681) } else { MINT },
            );
            self.commands.entity(id).insert(Clock);
        }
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

    fn practice(&mut self, state: &State, session: &Session, edge: f32) {
        let game = &state.game;
        let width = (self.w - 2. * edge - 54.).min(344.);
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
            let button = (width - 86.) / 2.;
            for (team, title) in ["Red", "Blue"].into_iter().enumerate() {
                let selected = game.turn == team;
                let color = [RED, BLUE][team];
                self.button(
                    [edge + 78. + button * team as f32, row, button - 2., 42.],
                    Action::Color(team as u8),
                    title,
                    if selected { color } else { ICE },
                    if selected { WHITE } else { color },
                    15.,
                );
            }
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
        if g.practice {
            self.practice(state, session, edge);
        } else {
            self.board(state, edge, menu.expanded);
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
            let button = self.panel(area, 21., WHITE);
            self.hit(button, Action::Spin, WHITE);
            let symbol = self.image([area[0] + 10., area[1] + 9., 24., 24.], &self.art.spin);
            if !session.clockwise {
                self.commands
                    .entity(symbol)
                    .insert(UiTransform::from_scale(Vec2::new(-1., 1.)));
            }
            let label = if session.clockwise { "CW" } else { "CCW" };
            let text = self.text([area[0] + 35., area[1], 44., 42.], label, 16., SEA);
            for entity in [button, symbol, text] {
                self.commands
                    .entity(entity)
                    .insert(crate::input::RotationBadge);
            }
        }
    }

    fn banner(&mut self, text: &str, alert: bool, playing: bool, expanded: bool) {
        let width = (text.chars().count() as f32 * 8.6 + 32.).min(self.w - 18.);
        let x = (self.w - width) * 0.5;
        let y = if playing && x < 373. {
            if expanded { 195. } else { 112. }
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
    loaded: bool,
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
        loaded: session.loaded,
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
        if !s.started || finished(s) {
            ui.overlay(s, session.loaded, connection(s, session.connected));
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
    sky: Handle<Image>,
    logo: Handle<Image>,
    rock: Handle<Image>,
    spin: Handle<Image>,
    hammer: Handle<Image>,
}

fn artwork(mut commands: Commands, mut images: ResMut<Assets<Image>>) {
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
        sky: paint(1200, 820, sky),
        logo: paint(1200, 348, logo),
        rock: paint(1100, 748, rock),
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

fn letters(x: f32, y: f32) -> bool {
    if !(0.0..=1080.).contains(&x) || !(0.0..=195.).contains(&y) {
        return false;
    }
    let i = (x / 180.) as i32;
    let x = x % 180.;
    if x > 165. {
        return false;
    }
    let outer = (x - 82.5).abs() + (y - 97.5).abs() < 148.;
    match i {
        0 => outer && (x < 54. || y < 47. || y > 148. || (x >= 111. && !(68.0..127.).contains(&y))),
        1 => (outer || y < 45.) && (x < 54. || x > 111. || y > 148.),
        2 | 5 => {
            let bowl = y <= 119.
                && x + (y - 59.5).abs() <= 193.
                && !(x > 53. && x < 112. && y > 43. && y < 78.);
            bowl || x < 54.
                || (x > 75. + (y - 119.) * 0.38 && x < 133. + (y - 119.) * 0.48 && y > 110.)
        }
        3 => x < 55. || y > 147.,
        4 => x < 54. || y < 44. || y > 150. || ((76.0..118.).contains(&y) && x < 139.),
        _ => false,
    }
}

fn logo(x: f32, y: f32) -> u32 {
    let y = y * 348. - 53. + (x - 0.5) * 59.;
    let x = x * 1200. - 60. + (y - 98.) * 0.17;
    if letters(x, y) {
        return if y < 96. {
            0xffffff
        } else {
            blend(0xe5f4ff, 0xffffff, (y - 96.) / 100.)
        };
    }
    let outline = |d: f32| {
        [
            (-17., 0.),
            (17., 0.),
            (0., 17.),
            (0., -17.),
            (-12., -12.),
            (12., -12.),
            (-12., 12.),
            (12., 12.),
        ]
        .into_iter()
        .any(|(u, v)| letters(x + u, y + v - d))
    };
    if outline(0.) || outline(22.) {
        0x0d2959
    } else if outline(34.) {
        0x3471c5
    } else {
        0
    }
}

fn rock(x: f32, y: f32) -> u32 {
    let u = (x - 0.5) * 1.02 + (y - 0.74) * 0.25;
    let v = (y - 0.74) * 2.25;
    let r = u * u + v * v;
    let mut c = if r < 0.014 {
        0xffffff
    } else if r < 0.056 {
        0xff3f50
    } else if r < 0.124 {
        0xfaffff
    } else if r < 0.232 {
        0x2672d6
    } else {
        0
    };
    if ((x - 0.55) / 0.34).powi(2) + ((y - 0.73) / 0.074).powi(2) < 1. {
        c = blend(c, 0x0a285b, 0.48);
    }
    for (a, b, length) in [
        (0.02, 0.52, 0.27),
        (0.11, 0.477, 0.21),
        (0.075, 0.575, 0.16),
        (0.72, 0.827, 0.23),
        (0.8, 0.875, 0.12),
    ] {
        if (a..a + length).contains(&x) && (y - b + 0.09 * (x - a)).abs() < 0.006 {
            c = 0xffffff;
        }
    }
    let x = (x - 0.52) * 1000.;
    let y = (y - 0.44) * 680.;
    let (u, v) = (x * 0.99 - y * 0.143, x * 0.143 + y * 0.99);
    let ell = |x: f32, y: f32, w: f32, h: f32| ((u - x) / w).powi(2) + ((v - y) / h).powi(2) < 1.;
    let body = |w: f32, h: f32| (u / w).powi(2) + ((v - v.clamp(-5., 78.)) / h).powi(2) < 1.;
    if body(303., 120.) {
        c = 0x0c2850;
        if body(290., 106.) {
            let z = (1. - (u / 290.).powi(2)).max(0.).sqrt();
            c = if v > 64. + 87. * z {
                0x5e809e
            } else if v > 49. + 72. * z {
                0x142d51
            } else if v > 27. + 72. * z {
                blend(0x6a8aad, 0x1a3c64, (u + 240.) / 520.)
            } else if v > 14. + 70. * z {
                0xc1dcf1
            } else {
                blend(0xe0f1ff, 0x6688ad, (v + 80. + u * 0.19) / 190.)
            };
            let grain = ((u * 0.29).floor() * 31. + (v * 0.38).floor() * 13.).rem_euclid(41.);
            if grain < 2. || grain > 38. {
                c = blend(c, if grain < 2. { 0x1b3859 } else { 0xffffff }, 0.25);
            }
            if u < 0. && (v - 56. * z).abs() < 4. {
                c = 0xf6fcff;
            }
        }
    }
    if ell(0., -28., 227., 78.) {
        c = 0x132b4a;
    }
    if ell(0., -42., 212., 75.) {
        c = 0x891434;
    }
    if ell(0., -53., 207., 73.) {
        c = blend(0xff4d47, 0xb60733, (v + 35.) / 57.);
    }
    if ell(0., -62., 203., 62.) {
        c = 0xff4847;
    }
    if ell(14., -59., 143., 41.) {
        c = 0xd61033;
    }
    let handle = |border: f32| {
        let grip = (u - u.clamp(-192., 54.)).powi(2) + (v + 214.).powi(2) < (27. + border).powi(2);
        let neck = (u + 4. + (v + 50.) * 0.14).abs() < 79. + border && v < -55. && v > -216.;
        grip || neck || ell(-4., -55., 79. + border, 22. + border)
    };
    if handle(9.) {
        c = 0x721636;
    }
    if handle(0.) {
        c = blend(0xff7355, 0xe10928, (v + 241.) / 140.);
        if u < 32. && v > -188. {
            c = 0xab0e31;
        }
        if (v + 225.).abs() < 4. && (-193.0..48.0).contains(&u) {
            c = 0xffcfad;
        }
    }
    if (v + 78.).abs() < 3. && (-166.0..-123.0).contains(&u) {
        c = 0xffc1a8;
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
