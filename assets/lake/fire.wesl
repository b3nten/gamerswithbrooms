import bevy_pbr::render::{
    forward_io::{Vertex, decompress_vertex},
    mesh_functions::get_world_from_local,
    mesh_view_bindings::{view, globals},
};

struct FireParticle {
    @builtin(position) position: vec4<f32>,
    @location(0) corner: vec2<f32>,
    @location(1) emission: vec3<f32>,
}

@vertex
fn vertex(input: Vertex) -> FireParticle {
    let particle = decompress_vertex(input, input.instance_index);
    let phase = particle.uv_b.x;
    let spark = particle.uv_b.y > 0.5;
    let seed = phase * 63.7;
    let lifetime = select(0.68, 1.58, spark) * (1. + 0.24 * sin(seed));
    let cycle = globals.time / lifetime + phase;
    let age = fract(cycle);
    let variation = sin(floor(cycle) * 13.71 + seed);
    let rise = particle.position.y * age * (0.88 + 0.14 * variation);

    // Flames converge above the logs. Lighter embers escape into the breeze.
    let wind = vec2(0.12, -0.045) * rise * rise;
    let curl = vec2(sin(globals.time * 7. - 6. * rise), cos(globals.time * 5. - 4. * rise));
    let eddy = vec2(sin(seed + age * 8.), cos(seed + age * 5. + variation));
    let drift = wind + rise * (0.085 * curl + select(0.135, 0.22, spark) * eddy);
    let base = particle.position.xz * (1. - age * select(0.58, 0.18, spark));
    let center = get_world_from_local(input.instance_index) * vec4(base.x + drift.x, rise, base.y + drift.y, 1.);

    // Stretch along the projected vertical only. From above, each particle
    // has a round footprint and its height is resolved by the depth buffer.
    let right = view.world_from_view[0].xyz;
    let up = view.world_from_view[1].xyz;
    let corner = particle.uv * 2. - 1.;
    let size = select(0.115 * (1. - 0.73 * age), 0.010, spark) * (1. + 0.24 * variation);
    let offset = right * corner.x + up * corner.y * (1. + 1.85 * abs(up.y));
    let fade = smoothstep(0., 0.12, age) * (1. - smoothstep(0.54, 1., age));
    let flame = mix(vec3(0.59, 0.176, 0.02), vec3(0.61, 0.036, 0.002), smoothstep(0.14, 0.76, age));
    let ember = vec3(2.3, 0.65, 0.065) * (0.76 + 0.24 * sin(seed + age * 27.));
    var output: FireParticle;
    output.position = view.clip_from_world * vec4(center.xyz + size * offset, 1.);
    output.corner = corner;
    output.emission = select(flame, ember, spark) * fade;
    return output;
}

@fragment
fn fragment(input: FireParticle) -> @location(0) vec4<f32> {
    let glow = max(0., 1. - dot(input.corner, input.corner));
    return vec4(input.emission * glow * glow, 0.);
}
