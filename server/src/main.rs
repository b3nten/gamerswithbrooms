mod game;
#[path = "../../map.rs"]
mod map;
#[path = "../../physics.rs"]
mod physics;
#[cfg(test)]
mod tests;

use axum::{
    Router,
    extract::{
        State,
        ws::{Message, WebSocket, WebSocketUpgrade},
    },
    routing::get,
};
use game::Game;
use physics::{PracticeEdit, ROCKS_PER_COLOR, Telemetry, Tuning};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{
    collections::HashMap,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};
use tokio::sync::mpsc::{self, Sender};
use tower_http::{compression::CompressionLayer, services::ServeDir};

#[derive(Deserialize, Serialize, Clone)]
struct Settings {
    #[serde(default)]
    map: map::Map,
    #[serde(default)]
    practice: bool,
    rocks: u8,
    ends: u8,
    guard: u8,
    tick: bool,
}

impl Settings {
    fn valid(&self) -> bool {
        (2..=8).contains(&self.rocks)
            && (1..=10).contains(&self.ends)
            && self.guard < self.rocks * 2
    }
}

#[derive(Deserialize)]
#[serde(tag = "type", rename_all = "lowercase")]
enum Input {
    Create {
        name: String,
        #[serde(flatten)]
        settings: Settings,
    },
    Join {
        code: String,
        name: String,
    },
    Resume {
        code: String,
        token: String,
    },
    Ready,
    Edit {
        edit: PracticeEdit,
        revision: u64,
    },
    Tune {
        tuning: Tuning,
        revision: u64,
    },
    Throw {
        angle: f32,
        speed: f32,
        clockwise: bool,
        revision: u64,
    },
    Aim {
        target: [f32; 2],
        revision: u64,
    },
    Sweep {
        brush: Option<[f32; 3]>,
        dx: f32,
        dy: f32,
        revision: u64,
    },
    Forfeit,
}

type Rooms = Arc<Mutex<HashMap<String, Room>>>;
type Session = (String, usize);

struct Player {
    name: String,
    token: String,
    connection: Option<Sender<String>>,
    ready: bool,
    grace: u32,
    misses: u8,
    aim: [f32; 2],
}

impl Player {
    fn new(name: String) -> Self {
        Self {
            name: name.trim().chars().take(20).collect(),
            token: format!("{:032x}", rand::random::<u128>()),
            connection: None,
            ready: false,
            grace: 1800,
            misses: 0,
            aim: [0., physics::TEE],
        }
    }
}

struct Room {
    settings: Settings,
    game: Game,
    players: [Player; 2],
    joined: bool,
    started: bool,
    clock: u32,
    revision: u64,
    sweep: (f32, f32),
    stroke: Option<(f32, f32)>,
    brush: Option<([f32; 3], u32)>,
    reason: Option<&'static str>,
    age: u32,
    finished: u32,
    dirty: bool,
}

impl Room {
    fn new(mut settings: Settings, name: String) -> Self {
        let game = if settings.practice {
            settings.rocks = ROCKS_PER_COLOR as u8;
            settings.ends = 1;
            settings.guard = 0;
            settings.tick = false;
            Game::practice()
        } else {
            Game::new(
                settings.rocks,
                settings.ends,
                settings.guard,
                settings.tick,
                rand::random_range(0..2),
            )
        };
        Self {
            settings,
            game,
            players: [Player::new(name), Player::new(String::new())],
            joined: false,
            started: false,
            clock: 900,
            revision: 0,
            sweep: (0., 0.),
            stroke: None,
            brush: None,
            reason: None,
            age: 0,
            finished: 0,
            dirty: true,
        }
    }

    fn online(&self) -> [bool; 2] {
        self.players
            .each_ref()
            .map(|player| player.connection.is_some())
    }

    fn lose(&mut self, seat: usize, reason: &'static str) {
        self.game.winner = Some(1 - seat as u8);
        self.game.telemetry = Telemetry::default();
        self.reason = Some(reason);
        self.dirty = true;
    }

    fn input(&mut self, seat: usize, input: Input) {
        if self.game.winner.is_some() || (self.game.practice && seat != 0) {
            return;
        }
        match input {
            Input::Ready => {
                self.players[seat].ready = true;
                self.started = self.game.practice || self.players.iter().all(|player| player.ready);
                self.dirty = true;
            }
            Input::Forfeit if !self.game.practice => self.lose(seat, "Forfeit"),
            Input::Tune { tuning, revision }
                if seat == 0
                    && revision == self.revision
                    && !self.game.moving
                    && tuning.valid() =>
            {
                self.game.tuning = tuning;
                self.dirty = true;
            }
            _ if !self.started || (!self.game.practice && seat != self.game.turn as usize) => (),
            Input::Edit { edit, revision } if revision == self.revision => {
                self.dirty |= self.game.edit(edit);
            }
            Input::Throw {
                angle,
                speed,
                clockwise,
                revision,
            } if revision == self.revision
                && !self.game.moving
                && (self.game.practice || self.online() == [true, true])
                && angle.abs() <= 10f32.to_radians()
                && (0.01..=physics::release_speed(1.)).contains(&speed) =>
            {
                if self.game.throw(angle, speed, clockwise) {
                    self.players[seat].misses = 0;
                    self.dirty = true;
                }
            }
            Input::Aim { target, revision }
                if revision == self.revision
                    && !self.game.practice
                    && !self.game.moving
                    && self.online() == [true, true]
                    && (0..2).all(|i| {
                        (physics::AIM_MIN[i]..=physics::AIM_MAX[i]).contains(&target[i])
                    }) =>
            {
                self.players[seat].aim = target;
                self.dirty = true;
            }
            Input::Sweep {
                dx,
                dy,
                revision,
                brush,
            } if revision == self.revision
                && self.game.moving
                && dx.abs() <= 1.
                && dy.abs() <= 1. =>
            {
                self.stroke = Some((dx, dy));
                if let Some([x, z, angle]) = brush
                    && x.hypot(z) <= 0.251
                    && angle.abs() <= std::f32::consts::PI
                    && !self.game.telemetry.contact
                {
                    // Keep the visual pose for 200 ms, independently of sweep physics.
                    self.brush = Some(([x, z, angle], self.age + 4));
                }
            }
            _ => (),
        }
    }

    fn next(&mut self) {
        self.revision += 1;
        self.clock = 900;
        self.sweep = (0., 0.);
        self.stroke = None;
        self.brush = None;
        self.dirty = true;
    }

    fn advance(&mut self) -> bool {
        self.age += 1;
        if self.game.winner.is_some() {
            self.finished += 1;
            return self.finished < 2400;
        }
        if !self.started && self.age >= 18000 {
            self.lose(usize::from(self.players[0].ready), "Lobby expired");
            return true;
        }
        let online = self.online();
        for (seat, connected) in online.into_iter().enumerate() {
            if !connected && (seat == 0 || self.joined) {
                self.players[seat].grace -= 1;
                if self.players[seat].grace == 0 {
                    if self.game.practice {
                        return false;
                    }
                    self.lose(seat, "Disconnected");
                    return true;
                }
            }
        }
        if self.game.moving {
            if let Some((dx, dy)) = self.stroke.take() {
                self.sweep = sweeping(dx, dy);
            } else {
                self.sweep.0 *= 0.65;
                self.sweep.1 *= 0.65;
            }
            for _ in 0..6 {
                self.game.step(self.sweep.0, self.sweep.1);
                if !self.game.moving {
                    self.next();
                    break;
                }
            }
        } else if !self.game.practice && self.started && online == [true, true] {
            self.clock -= 1;
            if self.clock == 0 {
                let seat = self.game.turn as usize;
                self.players[seat].misses += 1;
                if self.players[seat].misses >= 2 {
                    self.lose(seat, "Two missed shots")
                } else {
                    self.game.miss();
                    self.next()
                }
            }
        }
        true
    }

    fn publish(&mut self, code: &str) {
        let brush = self
            .brush
            .filter(|(_, until)| {
                self.age <= *until && !self.game.telemetry.contact && self.game.winner.is_none()
            })
            .map(|(pose, _)| pose);
        if !self.dirty {
            if self.finished > 0
                || (!self.started && !self.joined && self.players[0].connection.is_some())
            {
                return;
            }
            if !self.age.is_multiple_of(20) {
                if self.game.moving {
                    let positions: Vec<_> = self
                        .game
                        .stones
                        .iter()
                        .map(|stone| {
                            [
                                stone.id as i64,
                                (stone.x * 1000.).round() as i64,
                                (stone.z * 1000.).round() as i64,
                                (stone.spin * 1000.).round() as i64,
                            ]
                        })
                        .collect();
                    let packet = json!({
                        "positions": positions,
                        "brush": brush,
                        "telemetry": self.game.telemetry,
                    })
                    .to_string();
                    for player in &self.players {
                        if let Some(channel) = &player.connection {
                            let _ = channel.try_send(packet.clone());
                        }
                    }
                }
                return;
            }
        }
        self.dirty = false;
        let mut state = json!({
            "code": code,
            "game": self.game,
            "aim": self.players[self.game.turn as usize].aim,
            "brush": brush,
            "started": self.started,
            "revision": self.revision,
            "reason": self.reason,
            "online": self.online(),
            "names": [self.players[0].name, self.joined.then_some(&self.players[1].name)],
            "grace": self.players.each_ref().map(|player| player.grace.div_ceil(20)),
            "clock": self.clock.div_ceil(20),
            "map": self.settings.map,
            "rocks": self.settings.rocks,
            "ends": self.settings.ends,
            "guard": self.settings.guard,
            "tick": self.settings.tick,
        });
        for (seat, player) in self.players.iter_mut().enumerate() {
            state["seat"] = json!(seat);
            if let Some(connection) = &player.connection
                && connection.try_send(state.to_string()).is_err()
            {
                player.connection = None;
                self.dirty = true;
            }
        }
    }
}

fn sweeping(dx: f32, dy: f32) -> (f32, f32) {
    let speed = dx.hypot(dy);
    if speed < 0.001 {
        return (0., 0.);
    }
    let diagonal = 2. * dx * dy / (speed * speed);
    let strength = speed.min(1.);
    // At 45 degrees retain a quarter of straight carry and full steering.
    (strength * (1. - 0.75 * diagonal.abs()), strength * diagonal)
}

fn enter(
    rooms: &mut HashMap<String, Room>,
    input: Input,
    connection: &Sender<String>,
) -> Result<Session, &'static str> {
    if let Input::Create { name, .. } | Input::Join { name, .. } = &input
        && (name.trim().is_empty() || name.chars().any(char::is_control))
    {
        return Err("Invalid player name");
    }
    let (code, seat) = match input {
        Input::Create { name, settings } if settings.valid() && rooms.len() < 2048 => {
            let code = loop {
                let alphabet = b"ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
                let candidate: String = (0..6)
                    .map(|_| alphabet[rand::random_range(0..alphabet.len())] as char)
                    .collect();
                if !rooms.contains_key(&candidate) {
                    break candidate;
                }
            };
            rooms.insert(code.clone(), Room::new(settings, name));
            (code, 0)
        }
        Input::Join { code, name } => {
            let room = rooms.get_mut(&code).ok_or("Invite not found")?;
            if room.game.practice || room.joined || room.game.winner.is_some() {
                return Err("Game full or finished");
            }
            room.joined = true;
            room.players[1] = Player::new(name);
            (code, 1)
        }
        Input::Resume { code, token } => {
            let room = rooms.get(&code).ok_or("Session expired")?;
            let seat = room
                .players
                .iter()
                .position(|player| player.token == token)
                .ok_or("Session expired")?;
            (code, seat)
        }
        _ => return Err("Invalid settings or server full"),
    };
    let room = rooms.get_mut(&code).unwrap();
    let player = &mut room.players[seat];
    player.connection = Some(connection.clone());
    room.dirty = true;
    let _ = connection.try_send(json!({"token":player.token,"code":code}).to_string());
    Ok((code, seat))
}

fn receive(
    rooms: &Rooms,
    session: &mut Option<Session>,
    connection: &Sender<String>,
    input: Input,
) {
    let mut rooms = rooms.lock().unwrap();
    if let Some((code, seat)) = session {
        if let Some(room) = rooms.get_mut(code)
            && room.players[*seat]
                .connection
                .as_ref()
                .is_some_and(|current| current.same_channel(connection))
        {
            room.input(*seat, input)
        }
    } else {
        match enter(&mut rooms, input, connection) {
            Ok(identity) => *session = Some(identity),
            Err(error) => {
                let _ = connection.try_send(json!({"error":error}).to_string());
            }
        }
    }
}

async fn serve(mut socket: WebSocket, rooms: Rooms) {
    let (connection, mut outgoing) = mpsc::channel(8);
    let mut session = None;
    let mut heartbeat = tokio::time::interval(Duration::from_secs(4));
    let mut last = Instant::now();
    let mut budget = 200;
    loop {
        let reply = tokio::select! {
            incoming=socket.recv()=>{
                let Some(Ok(message))=incoming else{break};
                last=Instant::now();
                match message {
                    Message::Close(_)=>break,
                    Message::Text(text)=>{
                        if budget==0 {break}
                        budget-=1;
                        if let Ok(input)=serde_json::from_str(&text){receive(&rooms,&mut session,&connection,input)}
                    }
                    _=>(),
                }
                continue
            }
            Some(text)=outgoing.recv()=>Message::Text(text.into()),
            _=heartbeat.tick()=>{
                if last.elapsed().as_secs()>=12 || (session.is_some() && connection.strong_count()==1) {break}
                budget=200;
                Message::Ping(Default::default())
            }
        };
        if !matches!(
            tokio::time::timeout(Duration::from_secs(3), socket.send(reply)).await,
            Ok(Ok(()))
        ) {
            break;
        }
    }
    if let Some((code, seat)) = session
        && let Some(room) = rooms.lock().unwrap().get_mut(&code)
        && room.players[seat]
            .connection
            .as_ref()
            .is_some_and(|current| current.same_channel(&connection))
    {
        room.players[seat].connection = None;
        room.dirty = true;
    }
}

#[tokio::main]
async fn main() {
    let rooms = Rooms::default();
    let active = rooms.clone();
    tokio::spawn(async move {
        let mut interval = tokio::time::interval(Duration::from_millis(50));
        loop {
            interval.tick().await;
            active.lock().unwrap().retain(|code, room| {
                let keep = room.advance();
                room.publish(code);
                keep
            });
        }
    });
    let app = Router::new()
        .route(
            "/ws",
            get(
                |ws: WebSocketUpgrade, State(rooms): State<Rooms>| async move {
                    ws.max_message_size(1024)
                        .on_upgrade(move |socket| serve(socket, rooms))
                },
            ),
        )
        .fallback_service(ServeDir::new("dist").precompressed_gzip())
        .layer(CompressionLayer::new())
        .with_state(rooms);
    let address = std::env::var("BIND").unwrap_or_else(|_| "127.0.0.1:8080".into());
    let listener = tokio::net::TcpListener::bind(&address).await.unwrap();
    println!("gamerswithbrooms listening on {address}");
    axum::serve(listener, app).await.unwrap();
}
