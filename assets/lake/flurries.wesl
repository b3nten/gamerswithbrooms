import bevy_pbr::render::{forward_io::{Vertex, VertexOutput, decompress_vertex}, mesh_view_bindings::{view, globals}};

@vertex
fn vertex(input: Vertex) -> VertexOutput {
    let particle = decompress_vertex(input, input.instance_index);
    let seed = particle.position;
    let time = globals.time;
    let angle = seed.z * 3. + seed.x;
    let speed = 0.48 + 0.17 * sin(angle);
    let height = 12. * fract((seed.y - time * speed) / 12.);
    let drift = 0.28 * sin(time * 0.88 + angle) + 0.11 * sin(2.3 * time + seed.x);
    let across = seed.x + drift + (12. - height) * 0.14;
    let along = seed.z + 0.37 * sin(time + angle * 2.);
    let center = vec3(across, height, along);
    let distance = length(center - view.world_position);
    let radius = (0.0076 + 0.004 * sin(seed.z * 23.)) + 0.00077 * distance;
    let corner = (particle.uv * 2. - 1.) * radius;
    let position = center + view.world_from_view[0].xyz * corner.x + view.world_from_view[1].xyz * corner.y * 1.22;
    let fade = smoothstep(1.7, 4., distance) * (1. - smoothstep(12., 32., distance));
    let melt = smoothstep(0.18, 1.55, height) * (1. - smoothstep(10., 12., height));
    let sparkle = 0.75 + 0.25 * sin(angle + time * 2.2);
    var output: VertexOutput;
    output.position = view.clip_from_world * vec4(position, 1.);
    output.world_position = vec4(position, select(fade * melt * sparkle, 0., view.clip_from_view[3][3] == 1.));
    output.uv = particle.uv;
    return output;
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let offset = input.uv - 0.5;
    let alpha = (1. - smoothstep(0.005, 0.245, dot(offset, offset))) * input.world_position.w;
    return vec4(vec3(0.38, 0.52, 0.7) * (0.34 * alpha), 0.);
}
