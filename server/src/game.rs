use crate::physics::{
    BACK, HOG, HOUSE, PracticeEdit, RADIUS, ROCKS_PER_COLOR, SIDE, TEE, Telemetry, Tuning,
    open_spot, release_speed, release_spin,
};
use glam::Vec2;
use serde::Serialize;

const RELEASE: f32 = -20.8;
const DT: f32 = 1.0 / 120.0;

#[derive(Clone, Serialize)]
pub struct Stone {
    pub id: u64,
    pub team: u8,
    pub x: f32,
    pub z: f32,
    pub spin: f32,
    #[serde(skip)]
    velocity: Vec2,
    #[serde(skip)]
    omega: f32,
}

impl Stone {
    fn distance_sq(&self) -> f32 {
        self.x * self.x + (self.z - TEE).powi(2)
    }

    fn in_house(&self) -> bool {
        self.distance_sq() <= (HOUSE + RADIUS).powi(2)
    }

    fn guard(&self) -> bool {
        self.z < TEE && !self.in_house()
    }

    fn motion(&self, tuning: Tuning, weight: f32, bias: f32) -> Telemetry {
        let speed = self.velocity.length();
        let slow = (1.0 - speed.min(6.0) / 6.0).powi(2);
        let base = tuning.curl * slow / (speed + 0.3) * (self.omega / 0.8).clamp(-1.0, 1.0);
        let curl_rate = base * (1.0 + tuning.steering * bias * self.omega.signum());
        Telemetry {
            speed,
            spin_rate: self.omega,
            curl_rate,
            drag_reduction: tuning.carry * weight,
            sweep_curl: curl_rate - base,
            contact: false,
        }
    }

    fn slide(&mut self, tuning: Tuning, weight: f32, bias: f32) -> Telemetry {
        let mut motion = self.motion(tuning, weight, bias);
        let remaining = motion.speed - tuning.drag * (1.0 - motion.drag_reduction) * DT;
        if remaining < 0.012 {
            self.velocity = Vec2::ZERO;
            self.omega = 0.0;
            return Telemetry::default();
        }
        self.velocity = Vec2::from_angle(-motion.curl_rate * DT).rotate(self.velocity)
            * (remaining / motion.speed);
        self.omega = (self.omega.abs() - 0.018 * DT).max(0.0) * self.omega.signum();
        self.spin += self.omega * DT;
        motion.speed = remaining;
        motion.spin_rate = self.omega;
        motion
    }

    fn collide(&mut self, other: &mut Self) -> bool {
        let delta = Vec2::new(other.x - self.x, other.z - self.z);
        if delta.length_squared() >= (2.0 * RADIUS).powi(2) {
            return false;
        }
        let normal = delta.try_normalize().unwrap_or(Vec2::Y);
        let correction = normal * (RADIUS - 0.5 * delta.length());
        self.x -= correction.x;
        self.z -= correction.y;
        other.x += correction.x;
        other.z += correction.y;
        let relative = self.velocity - other.velocity;
        let closing = relative.dot(normal);
        if closing <= 0.0 {
            return false;
        }
        let impulse = closing * (1.0 + 0.999) * 0.5;
        let tangent = Vec2::new(normal.y, -normal.x);
        let slip = relative.dot(tangent) + RADIUS * (self.omega + other.omega);
        let friction = (slip / 6.0).clamp(-0.005 * impulse, 0.005 * impulse);
        let transfer = normal * impulse + tangent * friction;
        self.velocity -= transfer;
        other.velocity += transfer;
        self.omega -= 2.0 * friction / RADIUS;
        other.omega -= 2.0 * friction / RADIUS;
        true
    }
}

#[derive(Serialize)]
pub struct Game {
    pub practice: bool,
    pub turn: u8,
    pub moving: bool,
    pub winner: Option<u8>,
    pub hammer: u8,
    pub end: usize,
    pub shot: u8,
    pub scores: Vec<[u8; 2]>,
    pub stones: Vec<Stone>,
    pub delivered: Option<u64>,
    pub tuning: Tuning,
    pub telemetry: Telemetry,
    #[serde(skip)]
    rocks: u8,
    #[serde(skip)]
    ends: u8,
    #[serde(skip)]
    guard: u8,
    #[serde(skip)]
    tick: bool,
    #[serde(skip)]
    before: Vec<Stone>,
    #[serde(skip)]
    next_id: u64,
}

impl Game {
    pub fn new(rocks: u8, ends: u8, guard: u8, tick: bool, hammer: u8) -> Self {
        let hammer = hammer.min(1);
        Self {
            practice: false,
            turn: 1 - hammer,
            moving: false,
            winner: None,
            hammer,
            end: 1,
            shot: 0,
            scores: Vec::new(),
            stones: Vec::new(),
            delivered: None,
            tuning: Tuning::default(),
            telemetry: Telemetry::default(),
            rocks: rocks.clamp(1, 8),
            ends: ends.max(1),
            guard,
            tick,
            before: Vec::new(),
            next_id: 1,
        }
    }

    pub fn practice() -> Self {
        Self {
            practice: true,
            ..Self::new(ROCKS_PER_COLOR as u8, 1, 0, false, 1)
        }
    }

    fn available(&self, team: u8) -> bool {
        team < 2
            && self
                .stones
                .iter()
                .filter(|stone| stone.team == team)
                .count()
                < ROCKS_PER_COLOR
    }

    pub fn edit(&mut self, edit: PracticeEdit) -> bool {
        if !self.practice || self.moving || self.winner.is_some() {
            return false;
        }
        let vacant = |id, x, z| {
            open_spot(
                x,
                z,
                self.stones
                    .iter()
                    .filter(|stone| stone.id != id)
                    .map(|stone| (stone.x, stone.z)),
            )
        };
        match edit {
            PracticeEdit::Add { team, x, z } if self.available(team) && vacant(0, x, z) => {
                self.stones.push(Stone {
                    id: self.next_id,
                    team,
                    x,
                    z,
                    spin: 0.,
                    velocity: Vec2::ZERO,
                    omega: 0.,
                });
                self.next_id += 1;
            }
            PracticeEdit::Move { id, x, z } if vacant(id, x, z) => {
                let Some(stone) = self.stones.iter_mut().find(|stone| stone.id == id) else {
                    return false;
                };
                stone.x = x;
                stone.z = z;
            }
            PracticeEdit::Remove { id } => {
                let Some(index) = self.stones.iter().position(|stone| stone.id == id) else {
                    return false;
                };
                self.stones.remove(index);
            }
            PracticeEdit::Clear => self.stones.clear(),
            PracticeEdit::Color { team } if team < 2 => self.turn = team,
            _ => return false,
        }
        true
    }

    pub fn throw(&mut self, angle: f32, speed: f32, clockwise: bool) -> bool {
        if self.moving
            || self.winner.is_some()
            || (self.practice && !self.available(self.turn))
            || !angle.is_finite()
            || angle.abs() > 10.0_f32.to_radians()
            || !(0.0 < speed && speed <= release_speed(1.))
        {
            return false;
        }
        if self.shot < self.guard {
            self.before.clone_from(&self.stones);
        }
        let stone = Stone {
            id: self.next_id,
            team: self.turn,
            x: 0.0,
            z: RELEASE,
            spin: release_spin(clockwise),
            velocity: Vec2::new(angle.sin(), angle.cos()) * speed,
            omega: if clockwise { 0.8 } else { -0.8 },
        };
        self.telemetry = stone.motion(self.tuning, 0.0, 0.0);
        self.stones.push(stone);
        self.delivered = Some(self.next_id);
        self.next_id += 1;
        self.moving = true;
        true
    }

    pub fn step(&mut self, weight: f32, bias: f32) {
        if !self.moving {
            return;
        }
        let weight = if weight.is_finite() {
            weight.clamp(0.0, 1.0)
        } else {
            0.0
        };
        let bias = if bias.is_finite() {
            bias.clamp(-1.0, 1.0)
        } else {
            0.0
        };
        for stone in &mut self.stones {
            if stone.velocity == Vec2::ZERO {
                continue;
            }
            let delivered = self.delivered == Some(stone.id);
            let contact = self.telemetry.contact;
            let motion = if delivered && !contact {
                stone.slide(self.tuning, weight, bias)
            } else {
                stone.slide(self.tuning, 0.0, 0.0)
            };
            if delivered {
                self.telemetry = Telemetry { contact, ..motion };
            }
        }
        for _ in 0..2 {
            for stone in &mut self.stones {
                stone.x += stone.velocity.x * (DT * 0.5);
                stone.z += stone.velocity.y * (DT * 0.5);
            }
            self.stones.retain(|s| {
                s.x.abs() < SIDE - RADIUS
                    && s.z <= BACK + RADIUS
                    && (Some(s.id) == self.delivered || s.z >= HOG - RADIUS)
            });
            for i in 1..self.stones.len() {
                let (previous, rest) = self.stones.split_at_mut(i);
                let stone = &mut rest[0];
                for other in previous {
                    if stone.collide(other) && self.delivered == Some(stone.id) {
                        self.telemetry = Telemetry {
                            contact: true,
                            ..stone.motion(self.tuning, 0.0, 0.0)
                        };
                    }
                }
            }
        }
        if self.stones.iter().all(|s| s.velocity == Vec2::ZERO) {
            self.settle();
        } else if self.stones.last().map(|s| s.id) != self.delivered {
            self.telemetry = Telemetry {
                contact: self.telemetry.contact,
                ..Telemetry::default()
            };
        }
    }

    fn settle(&mut self) {
        self.stones.retain(|s| {
            Some(s.id) != self.delivered
                || s.z > HOG + RADIUS
                || (self.telemetry.contact && s.z >= HOG - RADIUS)
        });
        let foul = self.before.iter().any(|old| {
            old.team != self.turn
                && old.guard()
                && self
                    .stones
                    .iter()
                    .find(|s| s.id == old.id)
                    .is_none_or(|now| {
                        self.tick && old.x.abs() <= RADIUS && (now.x.abs() > RADIUS || !now.guard())
                    })
        });
        if foul {
            std::mem::swap(&mut self.stones, &mut self.before);
        }
        self.before.clear();
        self.moving = false;
        self.advance();
    }

    pub fn miss(&mut self) {
        if !self.moving && self.winner.is_none() {
            self.advance();
        }
    }

    fn score(&self) -> [u8; 2] {
        let mut nearest = [f32::INFINITY; 2];
        for stone in self.stones.iter().filter(|s| s.in_house()) {
            let distance = &mut nearest[stone.team as usize];
            *distance = distance.min(stone.distance_sq());
        }
        let mut points = [0; 2];
        for stone in self.stones.iter().filter(|s| s.in_house()) {
            let team = stone.team as usize;
            if stone.distance_sq() < nearest[1 - team] {
                points[team] += 1;
            }
        }
        points
    }

    fn advance(&mut self) {
        self.delivered = None;
        self.telemetry = Telemetry::default();
        if self.practice {
            return;
        }
        if self.shot + 1 < 2 * self.rocks {
            self.shot += 1;
            self.turn = 1 - self.turn;
            return;
        }
        let points = self.score();
        self.scores.push(points);
        if self.end >= usize::from(self.ends) {
            let margin: i64 = self
                .scores
                .iter()
                .map(|[r, b]| i64::from(*r) - i64::from(*b))
                .sum();
            if margin != 0 {
                self.winner = Some(u8::from(margin < 0));
                return;
            }
        }
        if points[0] > 0 {
            self.hammer = 1;
        } else if points[1] > 0 {
            self.hammer = 0;
        }
        self.turn = 1 - self.hammer;
        self.shot = 0;
        self.end += 1;
        self.stones.clear();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn place(game: &mut Game, team: u8, x: f32, z: f32) {
        game.stones.push(Stone {
            id: game.next_id,
            team,
            x,
            z,
            spin: 0.0,
            velocity: Vec2::ZERO,
            omega: 0.0,
        });
        game.next_id += 1;
    }

    fn run(game: &mut Game, weight: f32, bias: f32) {
        for _ in 0..3000 {
            game.step(weight, bias);
            if !game.moving {
                return;
            }
        }
        panic!("shot did not settle");
    }

    #[test]
    fn practice_edits_respect_bounds_capacity_and_motion() {
        use PracticeEdit::*;
        let mut game = Game::practice();
        let add = |team, x, z| Add { team, x, z };
        for invalid in [
            add(2, 0., TEE),
            add(0, SIDE, TEE),
            add(0, 0., HOG),
            add(0, 0., BACK + 1.),
            add(0, f32::NAN, TEE),
            Color { team: 2 },
        ] {
            assert!(!game.edit(invalid));
        }
        for index in 0..ROCKS_PER_COLOR {
            assert!(game.edit(add(0, -1.5 + index as f32 * 0.4, TEE)));
        }
        assert!(!game.edit(add(0, 0., 14.)));
        assert!(!game.throw(0., 4.78, true));
        assert!(!game.edit(add(1, -1.5, TEE)));
        assert!(!game.edit(Move {
            id: 2,
            x: -1.5,
            z: TEE
        }));
        assert!(game.edit(Move {
            id: 2,
            x: 0.,
            z: 14.
        }));
        assert_eq!(game.stones[1].z, 14.);
        assert!(game.edit(Remove { id: 2 }));
        assert!(!game.edit(Remove { id: 2 }));
        assert!(game.edit(Clear));
        assert!(game.stones.is_empty());
        for team in [1, 0] {
            assert!(game.edit(Color { team }));
            assert!(game.throw(0., 4.78, team == 1));
            assert!(!game.edit(Clear));
            assert!(!game.edit(Color { team: 1 - team }));
            run(&mut game, 0., 0.);
            assert_eq!(game.stones.last().unwrap().team, team);
        }
        assert_eq!(game.stones.len(), 2);
        assert!(game.scores.is_empty());
        assert_eq!(game.winner, None);
        assert!(!Game::new(6, 5, 2, true, 1).edit(add(0, 0., TEE)));
    }

    #[test]
    fn input_and_turn_validation() {
        let mut g = Game::new(8, 8, 5, true, 1);
        for (angle, speed) in [
            (f32::NAN, 4.8),
            (0.0, f32::NAN),
            (0.0, 6.1),
            (0.0, 0.0),
            (0.2, 5.0),
        ] {
            assert!(!g.throw(angle, speed, true));
        }
        assert!(g.throw(0.0, 4.0, true));
        assert_eq!(g.delivered, Some(g.stones[0].id));
        assert!(!g.throw(0.0, 4.8, true));
        g.miss();
        assert_eq!((g.turn, g.shot), (0, 0));
        run(&mut g, f32::NAN, f32::INFINITY);
        assert!(g.stones.is_empty());
        assert_eq!((g.turn, g.shot), (1, 1));
        assert!(g.throw(0.0, 6.0, false));
        run(&mut g, 0.0, 0.0);
        assert!(g.stones.is_empty());
        assert!(g.throw(0.15, 4.8, false));
        run(&mut g, 0.0, 0.0);
        assert!(g.stones.is_empty());
    }

    #[test]
    fn horizontal_sweep_only_changes_drag_and_diagonal_controls_turn() {
        for clockwise in [true, false] {
            let mut game = Game::new(8, 8, 5, true, 1);
            assert!(game.throw(0.0, 2.0, clockwise));
            let slide = |weight, bias| {
                let mut stone = game.stones[0].clone();
                stone.slide(game.tuning, weight, bias);
                stone.velocity
            };
            let free = slide(0.0, 0.0);
            let horizontal = slide(1.0, 0.0);
            assert!(horizontal.length() > free.length());
            let turn = |v: Vec2| v.x.atan2(v.y);
            assert!((turn(horizontal) - turn(free)).abs() < 1e-9);
            let right = slide(1.0, 1.0);
            let left = slide(1.0, -1.0);
            assert!(turn(right) - turn(horizontal) > 0.7 * turn(free).abs());
            assert!(turn(horizontal) - turn(left) > 0.7 * turn(free).abs());
        }
    }

    #[test]
    fn telemetry_matches_applied_drag_spin_and_turn() {
        for clockwise in [true, false] {
            for bias in [-1.0, 1.0] {
                let mut g = Game::new(4, 1, 0, false, 1);
                g.tuning = Tuning {
                    drag: 0.6,
                    curl: 0.24,
                    carry: 0.5,
                    steering: 0.25,
                };
                assert!(g.throw(0.0, 3.0, clockwise));
                let sign = if clockwise { 1.0 } else { -1.0 };
                assert_eq!(g.telemetry.speed, 3.0);
                assert_eq!(g.telemetry.spin_rate, sign * 0.8);
                let base = 0.24 * 0.25 / 3.3;
                g.step(0.75, bias);
                let motion = g.telemetry;
                let stone = &g.stones[0];
                assert_eq!(motion.drag_reduction, 0.375);
                assert_eq!(motion.speed, 3.0 - 0.6 * (1.0 - 0.375) * DT);
                assert!((stone.velocity.length() - motion.speed).abs() < 1e-6);
                assert_eq!(motion.spin_rate, sign * (0.8 - 0.018 * DT));
                assert_eq!(stone.spin, release_spin(clockwise) + motion.spin_rate * DT);
                assert!((motion.sweep_curl - bias * base * 0.25).abs() < 1e-8);
                assert!((motion.curl_rate - (sign * base + motion.sweep_curl)).abs() < 1e-8);
                let turn = stone.velocity.x.atan2(stone.velocity.y);
                assert!((turn / DT - motion.curl_rate).abs() < 1e-8);
            }
        }
    }

    #[test]
    fn contact_immediately_cancels_sweeping_and_tracks_only_the_delivered_stone() {
        let mut g = Game::new(4, 1, 0, false, 1);
        place(&mut g, 1, 0.1, 14.0);
        assert!(g.throw(0.0, 3.0, true));
        g.stones[1].z = 13.72;
        for _ in 0..2 {
            g.step(1.0, 1.0);
            assert!(g.telemetry.contact);
            assert_eq!(g.telemetry.drag_reduction, 0.0);
            assert_eq!(g.telemetry.sweep_curl, 0.0);
            assert!((g.telemetry.speed - g.stones[1].velocity.length()).abs() < 1e-6);
            assert_eq!(g.telemetry.spin_rate, g.stones[1].omega);
        }
        g.stones[1].x = -SIDE;
        g.step(1.0, 1.0);
        assert!(g.moving);
        assert_eq!(
            g.telemetry,
            Telemetry {
                contact: true,
                ..Telemetry::default()
            }
        );
        run(&mut g, 1.0, 1.0);
        assert_eq!(g.telemetry, Telemetry::default());
        assert!(g.throw(0.0, 3.0, false));
        assert!(!g.telemetry.contact);
    }

    #[test]
    fn power_band_covers_guards_through_back_line() {
        assert_eq!(release_speed(0.), 0.);
        assert_eq!(release_speed(1.), 6.);
        for i in 0..1000 {
            assert!(release_speed(i as f32 / 1000.) < release_speed((i + 1) as f32 / 1000.));
        }
        // Aim slightly against the curl, with default ice and no sweeping.
        for (power, target) in [(0.30, HOG + 0.44), (0.69, TEE), (0.80, BACK)] {
            for clockwise in [true, false] {
                let mut g = Game::practice();
                let angle = if clockwise { -0.03 } else { 0.03 };
                assert!(g.throw(angle, release_speed(power), clockwise));
                run(&mut g, 0., 0.);
                let stone = &g.stones[0];
                assert!(
                    (stone.z - target).abs() < 0.10,
                    "power {power}, z {}",
                    stone.z
                );
            }
        }
    }

    #[test]
    fn sweep_and_curl() {
        let draw = |clockwise, weight, bias| {
            let mut g = Game::new(8, 8, 5, true, 0);
            assert!(g.throw(0.0, 4.78, clockwise));
            run(&mut g, weight, bias);
            g.stones.remove(0)
        };
        let right = draw(true, 0.0, 0.0);
        let left = draw(false, 0.0, 0.0);
        assert!(right.x > 0.0 && right.spin > 0.0 && right.in_house());
        assert_eq!(right.x, -left.x);
        assert_eq!(right.spin, -left.spin);
        assert!(draw(true, 0.1, 0.0).z > right.z);
        assert!(draw(true, 0.0, 1.0).x > right.x);
        assert!(draw(false, 0.0, 1.0).x > left.x);
    }

    #[test]
    fn takeout_and_guard_window() {
        for (guard, team, restored) in [(2, 0, true), (1, 0, false), (2, 1, false)] {
            let mut g = Game::new(4, 1, guard, false, 1);
            g.miss();
            place(&mut g, team, 0.0, 14.0);
            assert!(g.throw(0.0, 6.0, true));
            let delivered = g.stones.last_mut().unwrap();
            delivered.z = 13.7;
            delivered.omega = 0.0;
            g.step(0.0, 0.0);
            assert!(g.telemetry.contact);
            run(&mut g, 0.0, 0.0);
            assert_eq!(g.stones.len(), 1);
            assert_eq!(g.stones[0].id == 1, restored);
            assert_eq!(g.shot, 2);
        }
    }

    #[test]
    fn no_tick_restores_entire_layout() {
        for (tick, x, z, restored) in [
            (true, 0.2, 14.0, true),
            (true, 0.0, TEE, true),
            (false, 0.2, 14.0, false),
            (true, 0.1, 14.0, false),
        ] {
            let mut g = Game::new(8, 1, 5, tick, 1);
            g.miss();
            place(&mut g, 0, 0.0, 13.0);
            place(&mut g, 1, 0.5, TEE);
            assert!(g.throw(0.0, 5.0, true));
            g.stones[0].x = x;
            g.stones[0].z = z;
            g.stones[1].x = 1.0;
            g.stones[2].z = 12.0;
            g.settle();
            assert_eq!(g.stones.len() == 2, restored);
            assert_eq!(g.stones[1].x == 0.5, restored);
        }
    }

    #[test]
    fn scoring_counts_biters_and_excludes_ties() {
        let mut g = Game::new(8, 1, 5, true, 1);
        place(&mut g, 0, HOUSE + RADIUS, TEE);
        place(&mut g, 0, -2.0, TEE);
        assert_eq!(g.score(), [1, 0]);
        place(&mut g, 0, 1.0, TEE);
        place(&mut g, 1, -1.0, TEE);
        assert_eq!(g.score(), [0, 0]);
        place(&mut g, 1, -0.5, TEE);
        place(&mut g, 1, 0.0, TEE);
        assert_eq!(g.score(), [0, 2]);
    }

    #[test]
    fn hammer_blanks_extra_ends_and_terminal_state() {
        let mut g = Game::new(1, 2, 0, false, 1);
        g.miss();
        assert!(g.throw(0.0, 4.78, true));
        run(&mut g, 0.0, 0.0);
        assert_eq!((g.hammer, g.turn, g.shot, g.end), (0, 1, 0, 2));
        g.miss();
        assert!(g.throw(0.0, 4.78, false));
        run(&mut g, 0.0, 0.0);
        g.miss();
        g.miss();
        assert_eq!((g.hammer, g.turn, g.end), (1, 0, 4));
        assert!(g.throw(0.0, 4.78, false));
        run(&mut g, 0.0, 0.0);
        g.miss();
        assert_eq!(g.winner, Some(0));
        assert!(!g.throw(0.0, 5.0, true));
        g.miss();
        assert_eq!(g.scores, [[0, 1], [1, 0], [0, 0], [1, 0]]);
    }
}
