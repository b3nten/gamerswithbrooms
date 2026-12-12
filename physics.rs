use serde::{Deserialize, Serialize};

pub const ROCKS_PER_COLOR: usize = 8;
pub const RADIUS: f32 = 0.145;
pub const SIDE: f32 = 4.75 / 2.0;
pub const TEE: f32 = 17.375;
pub const HOG: f32 = TEE - 6.401;
pub const HOUSE: f32 = 1.829;
pub const BACK: f32 = TEE + HOUSE;

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
#[serde(tag = "action", rename_all = "lowercase")]
pub enum PracticeEdit {
    Add { team: u8, x: f32, z: f32 },
    Move { id: u64, x: f32, z: f32 },
    Remove { id: u64 },
    Clear,
    Color { team: u8 },
}

pub fn open_spot(x: f32, z: f32, mut others: impl Iterator<Item = (f32, f32)>) -> bool {
    x.abs() < SIDE - RADIUS
        && (HOG + RADIUS..=BACK + RADIUS).contains(&z)
        && others.all(|(other_x, other_z)| {
            (x - other_x).powi(2) + (z - other_z).powi(2) >= (2. * RADIUS).powi(2)
        })
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Tuning {
    pub drag: f32,
    pub curl: f32,
    pub carry: f32,
    pub steering: f32,
}

impl Default for Tuning {
    fn default() -> Self {
        Self {
            drag: 0.30,
            curl: 0.09,
            carry: 0.225,
            steering: 0.8,
        }
    }
}

impl Tuning {
    pub fn valid(&self) -> bool {
        (0.15..=0.6).contains(&self.drag)
            && (0.0..=0.3).contains(&self.curl)
            && (0.0..=0.5).contains(&self.carry)
            && (0.0..=1.0).contains(&self.steering)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize, Default)]
pub struct Telemetry {
    pub speed: f32,
    pub spin_rate: f32,
    pub curl_rate: f32,
    pub drag_reduction: f32,
    pub sweep_curl: f32,
    pub contact: bool,
}
