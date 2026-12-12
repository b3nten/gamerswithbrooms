import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var stars: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var sky_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var aurora: texture_2d<f32>;

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let ray = normalize(input.world_position.xyz - view.world_position);
    let azimuth = atan2(ray.x, -ray.z);
    let altitude = asin(clamp(ray.y, -1., 1.));
    let uv = vec2(0.5 + azimuth * 0.15915494, 0.5 - altitude * 0.31830989);
    let background = textureSampleLevel(stars, sky_sampler, uv, 0.).rgb;
    let phase = globals.time * 0.093;
    let ripple = sin(azimuth * 6. + phase + altitude * 2.3);
    let drift = 0.005 * ripple + 0.0023 * sin(azimuth * 17. - phase * 1.7);
    let height = altitude + 0.018 * sin(azimuth * 3. - phase) + 0.007 * ripple + 0.011 * sin(azimuth * 23. - phase * 0.65);
    let polar = vec2(uv.x + drift, 1. - clamp(height, 0.001, 0.999));
    let curtain = textureSampleLevel(aurora, sky_sampler, polar, 0.).rgb;
    let intensity = 0.55 + 0.12 * sin(phase * 1.6 + azimuth * 9.) + 0.075 * sin(phase * 2.1 - azimuth * 24.);
    let veil = smoothstep(0.27, 0.6, altitude) * vec3(1.42, 0.75, 1.32) + (1. - smoothstep(0.27, 0.6, altitude)) * vec3(0.9, 1.05, 1.04);
    let radiance = curtain * curtain * intensity * veil * smoothstep(0.065, 0.18, altitude);
    return vec4(background + radiance * (1. - background), 1.);
}
