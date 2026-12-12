import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var dust: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var wind_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var<uniform> sun: vec4<f32>;

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    // Thin plumes of sunlit fines, moving along the banks in world space.
    let p = input.world_position.xyz;
    let ray = p - view.world_position;
    let height = 1. - input.uv.y;
    let gust = vec2(p.z * 0.038 + p.x * 0.023 + globals.time * 0.041, p.y * 0.29);
    let billow = textureSample(dust, wind_sampler, gust).r;
    let wisps = textureSample(dust, wind_sampler, gust * vec2(1.7, 2.6) - vec2(globals.time * 0.011, billow * 0.14)).r;
    let wind = smoothstep(0.34, 1., 0.66 * billow + 0.34 * wisps);
    let edge = 1. - smoothstep(0.23, 0.49, abs(input.uv.x - 0.5));
    let profile = smoothstep(0., 0.22, height) * (1. - smoothstep(0.22, 0.98, height));
    let density = wind * edge * profile * smoothstep(2., 9., length(ray));
    let light = pow(max(0., dot(normalize(ray), sun.xyz)), 5.);
    return vec4(vec3(1., 0.49, 0.23) * density * (0.11 + 0.48 * light), 0.);
}
