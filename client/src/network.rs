use crate::physics::{PracticeEdit, ROCKS_PER_COLOR, Telemetry, Tuning};
use bevy::prelude::*;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{cell::RefCell, collections::VecDeque};
use wasm_bindgen::{JsCast, closure::Closure};
use web_sys::{MessageEvent, WebSocket, window};

#[derive(Clone, Deserialize)]
pub struct Stone {
    pub id: u64,
    pub team: usize,
    pub x: f32,
    pub z: f32,
    pub spin: f32,
}

#[derive(Clone, Deserialize)]
pub struct Game {
    #[serde(default)]
    pub practice: bool,
    pub turn: usize,
    pub hammer: usize,
    pub end: usize,
    pub shot: u8,
    pub scores: Vec<[u8; 2]>,
    pub moving: bool,
    pub winner: Option<usize>,
    pub stones: Vec<Stone>,
    pub delivered: Option<u64>,
    pub tuning: Tuning,
    pub telemetry: Telemetry,
}

#[derive(Clone, Deserialize)]
pub struct State {
    #[serde(default)]
    pub map: crate::map::Map,
    #[serde(default = "center_aim")]
    pub aim: [f32; 2],
    pub brush: Option<[f32; 3]>,
    pub revision: u64,
    pub code: String,
    pub seat: usize,
    pub names: [Option<String>; 2],
    pub rocks: u8,
    pub ends: u8,
    pub guard: u8,
    pub tick: bool,
    pub online: [bool; 2],
    pub grace: [u32; 2],
    pub clock: u32,
    pub started: bool,
    pub reason: Option<String>,
    pub game: Game,
}

fn center_aim() -> [f32; 2] {
    [0., crate::physics::TEE]
}

impl State {
    pub fn my_turn(&self) -> bool {
        self.game.practice || self.game.turn == self.seat
    }

    pub fn available(&self, team: usize) -> bool {
        self.game
            .stones
            .iter()
            .filter(|stone| stone.team == team)
            .count()
            < ROCKS_PER_COLOR
    }

    pub fn edit(&self, edit: PracticeEdit) {
        if self.game.practice && !self.game.moving && self.started {
            send(json!({"type":"edit", "revision":self.revision, "edit":edit}));
        }
    }
}

#[derive(Default, Clone, Copy, PartialEq, Eq)]
pub enum HouseTool {
    #[default]
    Aim,
    Add(u8),
    Remove,
}

#[derive(Resource)]
pub struct Session {
    pub state: Option<State>,
    pub previous: Option<State>,
    pub received: f64,
    pub connected: bool,
    pub(crate) rink: crate::RinkLoad,
    pub notice: String,
    pub shot: bool,
    pub tool: HouseTool,
    pub clockwise: bool,
    pub blocked: bool,
}

impl Session {
    pub fn loaded(&self) -> bool {
        self.rink == crate::RinkLoad::Ready
    }
}

impl Default for Session {
    fn default() -> Self {
        Self {
            state: None,
            previous: None,
            received: 0.,
            connected: false,
            rink: crate::RinkLoad::Loading(0, 0),
            notice: String::new(),
            shot: false,
            tool: HouseTool::Aim,
            clockwise: true,
            blocked: false,
        }
    }
}

struct Connection {
    socket: WebSocket,
    _callback: Closure<dyn FnMut(MessageEvent)>,
}

thread_local! {
    static CHANNEL: RefCell<Option<Connection>> = const { RefCell::new(None) };
    static INBOX: RefCell<VecDeque<String>> = const { RefCell::new(VecDeque::new()) };
}

fn open() -> Option<Connection> {
    let location = window()?.location();
    let scheme = if location.protocol().ok()? == "https:" {
        "wss"
    } else {
        "ws"
    };
    let socket = WebSocket::new(&format!("{scheme}://{}/ws", location.host().ok()?)).ok()?;
    let callback = Closure::wrap(Box::new(|event: MessageEvent| {
        if let Some(text) = event.data().as_string() {
            INBOX.with_borrow_mut(|queue| queue.push_back(text));
        }
    }) as Box<dyn FnMut(MessageEvent)>);
    socket.set_onmessage(Some(callback.as_ref().unchecked_ref()));
    Some(Connection {
        socket,
        _callback: callback,
    })
}

pub fn send(packet: Value) {
    CHANNEL.with_borrow(|current| {
        if let Some(connection) = current {
            let _ = connection.socket.send_with_str(&packet.to_string());
        }
    });
}

// Reload with the tab's room credentials intact so the server can
// restore the player after a failed map request.
pub fn retry_rink() {
    if let Some(browser) = window() {
        let _ = browser.location().reload();
    }
}

pub fn leave() {
    if let Some(browser) = window() {
        if let Ok(Some(storage)) = browser.session_storage() {
            let _ = storage.remove_item("casual");
        }
        let _ = browser.location().reload();
    }
}

pub fn copy_code(code: &str) {
    if let Some(browser) = window() {
        if browser.is_secure_context() {
            drop(browser.navigator().clipboard().write_text(code));
        } else {
            enter_text("Copy invite code", code);
        }
    }
}

pub fn enter_text(prompt: &str, value: &str) -> String {
    window()
        .and_then(|browser| {
            browser
                .prompt_with_message_and_default(prompt, value)
                .ok()
                .flatten()
        })
        .unwrap_or_else(|| value.into())
}

pub fn network(
    mut session: ResMut<Session>,
    time: Res<Time<Real>>,
    mut retry: Local<f64>,
    mut clear: Local<f64>,
) {
    let now = time.elapsed_secs_f64();
    let connected = CHANNEL.with_borrow_mut(|current| {
        if current
            .as_ref()
            .is_some_and(|connection| connection.socket.ready_state() == WebSocket::CLOSED)
        {
            *current = None;
            *retry = now + 1.2;
        }
        if current.is_none()
            && now >= *retry
            && session
                .state
                .as_ref()
                .is_none_or(|state| state.game.winner.is_none())
        {
            *current = open();
            *retry = now + 2.;
        }
        current
            .as_ref()
            .is_some_and(|connection| connection.socket.ready_state() == WebSocket::OPEN)
    });
    if !session.notice.is_empty() && now > *clear {
        session.notice.clear();
    }
    let storage = || window().and_then(|browser| browser.session_storage().ok().flatten());
    if connected != session.connected {
        session.connected = connected;
        if connected
            && let Some(saved) = storage().and_then(|store| store.get_item("casual").ok().flatten())
            && let Ok(mut resume) = serde_json::from_str::<Value>(&saved)
            && resume.is_object()
        {
            resume["type"] = json!("resume");
            send(resume);
        }
    }
    INBOX.with_borrow_mut(|queue| {
        for text in queue.drain(..) {
            let Ok(packet) = serde_json::from_str::<Value>(&text) else {
                continue;
            };
            if let Some(error) = packet["error"].as_str() {
                if error == "Session expired" {
                    if let Some(store) = storage() {
                        let _ = store.remove_item("casual");
                    }
                    if session.state.is_some() {
                        leave();
                    }
                }
                session.notice = error.into();
                *clear = now + 4.;
            } else if packet.get("token").is_some() {
                if let Some(store) = storage() {
                    let _ = store.set_item("casual", &text);
                }
                if session.loaded() {
                    send(json!({"type":"ready"}));
                }
            } else if let Some(positions) = packet.get("positions") {
                if let Some(mut next) = session.state.clone()
                    && let Ok(rows) =
                        serde_json::from_value::<Vec<(u64, f32, f32, f32)>>(positions.clone())
                {
                    next.brush = serde_json::from_value(packet["brush"].clone()).ok();
                    if let Ok(sample) = serde_json::from_value(packet["telemetry"].clone()) {
                        next.game.telemetry = sample;
                    }
                    next.game.stones = rows
                        .into_iter()
                        .filter_map(|(id, x, z, spin)| {
                            let team = next.game.stones.iter().find(|stone| stone.id == id)?.team;
                            Some(Stone {
                                id,
                                team,
                                x: x / 1000.,
                                z: z / 1000.,
                                spin: spin / 1000.,
                            })
                        })
                        .collect();
                    session.previous = session.state.replace(next);
                    session.received = now;
                }
            } else if let Ok(next) = serde_json::from_value::<State>(packet) {
                if session
                    .state
                    .as_ref()
                    .is_none_or(|old| old.revision != next.revision)
                {
                    session.shot = false;
                    session.tool = HouseTool::Aim;
                }
                session.previous = session.state.replace(next);
                session.received = now;
            }
        }
    });
}
