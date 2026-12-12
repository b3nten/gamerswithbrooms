import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::globals};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var<uniform> source: vec4<f32>;

fn noise(point: vec2<f32>) -> f32 {
    let cell = floor(point);
    let blend = smoothstep(vec2(0.), vec2(1.), fract(point));
    let seed = dot(cell, vec2(13.31, 74.71));
    let values = fract(sin(vec4(seed) + vec4(0., 13.31, 74.71, 88.02)) * 4736.27);
    return mix(mix(values.x, values.y, blend.x), mix(values.z, values.w, blend.x), blend.y);
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let local = (input.uv - 0.5) * vec2(3.3, -3.3);
    let distance = length(local);
    let color = source.rgb * (0.14 * exp(-3.4 * distance) + 0.51 * exp(-10. * distance));
    if source.w > 1.5 {
        let air = globals.time;
        let rise = (1. - input.uv.y) * 5. - 0.1;
        let current = vec2(local.x * 2.8 - rise * 0.68, rise * 1.24 - air * 0.65);
        let eddy = noise(current + 0.38 * noise(current * 2.1)) - 0.5;
        let offset = local.x - 0.053 * rise * rise + 0.13 * rise * eddy + 0.044 * sin(4. * rise - air);
        let plume = exp(-pow(abs(offset) / (0.081 + max(rise, 0.) * 0.126), 2.));
        let haze = smoothstep(-0.04, 0.28, rise) * (1. - smoothstep(0.31, 4.8, rise));
        let opacity = haze * plume * (0.16 + 0.24 * eddy) * (1. - smoothstep(1.2, 1.6, abs(local.x)));
        return vec4(source.rgb * opacity, opacity * 0.58);
    }
    return vec4(color * (1. - smoothstep(1.18, 1.64, distance)), 0.);
}
