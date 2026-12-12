//! Keep distant rocks cheap in a crowded end. Swap only the mesh so the
//! same lacquer, team colours and transforms render in both camera passes.

use crate::{BROOM, MainView, Piece};
use bevy::{gltf::GltfMesh, prelude::*};

const PARTS: [&str; 5] = ["Granite", "Stripe", "Handle", "Steel", "Contact"];

#[derive(Resource)]
pub struct DistantRock(Handle<GltfMesh>);

pub fn load(assets: &AssetServer, loading: &mut Vec<UntypedHandle>) -> DistantRock {
    // Loading each primitive label separately starts concurrent downloads
    // of the same GLB on the web. One mesh owns all eight primitives.
    let model: Handle<GltfMesh> = assets.load(GltfAssetLabel::Mesh(0).from_asset("rock_lod.glb"));
    loading.push(model.clone().untyped());
    DistantRock(model)
}

#[derive(Component)]
pub struct StonePart {
    root: Entity,
    detail: Handle<Mesh>,
    index: usize,
}

pub fn register(
    mut commands: Commands,
    meshes: Query<
        (Entity, &Mesh3d, &bevy::gltf::GltfMaterialName),
        Added<bevy::gltf::GltfMaterialName>,
    >,
    parents: Query<&ChildOf>,
    pieces: Query<&Piece>,
) {
    for (id, mesh, material) in &meshes {
        let Some(index) = PARTS.iter().position(|name| *name == material.0) else {
            continue;
        };
        let Some(root) = parents
            .iter_ancestors(id)
            .find(|ancestor| pieces.get(*ancestor).is_ok_and(|p| p.0 != BROOM))
        else {
            continue;
        };
        commands.entity(id).insert(StonePart {
            root,
            detail: mesh.0.clone(),
            index,
        });
    }
}

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
enum Tier {
    Full,
    Medium,
    Distant,
}

// The granite silhouette deviates from a circle by at most 0.14 px at
// 32 px (24 sides) and 0.08 px at 72 px (48 sides). Keep a dead band
// around each transition as the stone rolls and the camera moves.
fn tier(height: u32, span: f32, previous: Tier) -> Tier {
    let diameter = 2. * crate::physics::RADIUS * height as f32 / span;
    if !diameter.is_finite() || diameter <= 0. {
        Tier::Full
    } else if diameter <= if previous == Tier::Distant { 32. } else { 28. } {
        Tier::Distant
    } else if diameter <= if previous == Tier::Full { 64. } else { 72. } {
        Tier::Medium
    } else {
        Tier::Full
    }
}

pub fn update(
    view: Single<(&Transform, &Projection, &Camera), With<MainView>>,
    pieces: Query<(&Transform, &Visibility), With<Piece>>,
    mut parts: Query<(&mut Mesh3d, &StonePart)>,
    proxies: Res<DistantRock>,
    models: Res<Assets<GltfMesh>>,
    meshes: Res<Assets<Mesh>>,
) {
    let Some(model) = models.get(&proxies.0) else {
        return;
    };
    let (eye, projection, camera) = *view;
    let height = camera.physical_viewport_size().map_or(0, |size| size.y);
    for (mut mesh, part) in &mut parts {
        let Ok((pose, visibility)) = pieces.get(part.root) else {
            continue;
        };
        if *visibility == Visibility::Hidden {
            continue;
        }
        let Some(low) = model.primitives.get(part.index) else {
            continue;
        };
        // tools/stone_lod.py refines only the granite, stripe and handle.
        // The socket and soft contact shadow share their distant geometry.
        let medium = model
            .primitives
            .get(PARTS.len() + part.index)
            .unwrap_or(low);
        let previous = if mesh.0 == part.detail {
            Tier::Full
        } else if mesh.0 == low.mesh {
            Tier::Distant
        } else {
            Tier::Medium
        };
        let span = match projection {
            Projection::Perspective(lens) => {
                let depth = (pose.translation - eye.translation).dot(*eye.forward());
                2. * (depth - crate::physics::RADIUS) * (lens.fov * 0.5).tan()
            }
            Projection::Orthographic(lens) => lens.area.height(),
            _ => 0.,
        };
        let wanted = match tier(height, span, previous) {
            Tier::Distant => &low.mesh,
            Tier::Medium => &medium.mesh,
            Tier::Full => &part.detail,
        };
        if mesh.0 != *wanted && meshes.contains(wanted) {
            mesh.0 = wanted.clone();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Tier::*, tier};

    #[test]
    fn overhead_detail_follows_physical_resolution() {
        assert_eq!(tier(780, 12.8, Full), Distant);
        assert_eq!(tier(2340, 12.8, Distant), Medium);
        assert_eq!(tier(2340, 11.8, Full), Medium);
        assert_eq!(tier(3840, 11.8, Medium), Full);
        assert_eq!(tier(0, 11.8, Distant), Full);
        assert_eq!(tier(780, 0., Medium), Full);
    }

    #[test]
    fn zoom_restores_detail_without_flickering_near_thresholds() {
        assert_eq!(tier(1200, 11.8, Distant), Distant);
        assert_eq!(tier(1200, 11.8, Medium), Medium);
        assert_eq!(tier(2340, 10., Medium), Medium);
        assert_eq!(tier(2340, 10., Full), Full);
        assert_eq!(tier(2340, 5., Distant), Full);
    }
}
