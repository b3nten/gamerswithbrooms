use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Map {
    #[default]
    Lake,
    Mars,
    Nyc,
    Desert,
    Kyoto,
    Alps,
    Rome,
    Atlantis,
    Eclipse,
}
