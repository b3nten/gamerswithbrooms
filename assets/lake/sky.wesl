import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var stars: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var sky_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var atmosphere: texture_2d<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(3) var<uniform> mars: vec4<f32>;

fn ares(ray: vec3<f32>, uv: vec2<f32>) -> vec3<f32> {
    let sun = normalize(vec3(-0.68, 0.211, -1.));
    let horizon = vec3(1.46, 0.46, 0.21);
    let height = max(0., ray.y);
    let haze = exp(-6.4 * height);
    let sunset = mix(vec3(0.017, 0.012, 0.046), vec3(0.38, 0.081, 0.053), exp(-3.6 * height));
    let wind = globals.time * 0.0015;
    let field = textureSampleLevel(stars, sky_sampler, uv * vec2(4., 2.), 0.).g;
    let streaks = textureSampleLevel(stars, sky_sampler, uv * vec2(2., 7.) + vec2(wind, 0.), 0.).r;
    let drift = textureSampleLevel(stars, sky_sampler, uv * vec2(4., 13.) + vec2(2.7 * wind, 0.), 0.).r;
    let dust = smoothstep(0.46, 1., streaks * 0.69 + drift * 0.31) * exp(-3. * height);
    var sky = mix(sunset, horizon, haze) + vec3(0.36, 0.195, 0.105) * dust;
    sky += vec3(0.68, 0.77, 1.) * field * smoothstep(0.16, 0.88, height);
    let angle = distance(ray, sun);
    sky += vec3(1., 0.72, 0.46) * (0.019 / (0.008 + angle * angle) + 5. * (1. - smoothstep(0.019, 0.022, angle)));

    // Resolve the globe in a tangent frame so it stays round as the camera pans.
    let axis = normalize(vec3(0.073, 0.147, -1.));
    let east = normalize(cross(axis, vec3(0., 1., 0.)));
    let north = cross(east, axis);
    let disc = vec2(dot(ray, east), dot(ray, north)) / 0.061;
    let radius = length(disc);
    let normal = vec3(disc, sqrt(max(0., 1. - radius * radius)));
    let light = clamp(dot(normal, normalize(vec3(-0.86, 0.4, 0.32))), 0., 1.);
    let globe = textureSampleLevel(atmosphere, sky_sampler, clamp(0.5 + disc * vec2(0.5, -0.5), vec2(0.002), vec2(0.998)), 0.).rgb;
    let rim = pow(1. - normal.z, 2.3);
    let terra = globe * (0.15 + light * 1.85) + vec3(0.08, 0.35, 0.96) * rim * (0.5 + light);
    let facing = max(0., dot(axis, ray));
    let halo = vec3(0.14, 0.35, 0.69) * exp(-7. * abs(radius - 1.)) * facing;
    return mix(sky, terra + sky * 0.21, facing * (1. - smoothstep(0.981, 1.01, radius))) + halo;
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let ray = normalize(input.world_position.xyz - view.world_position);
    let azimuth = atan2(ray.x, -ray.z);
    let altitude = asin(clamp(ray.y, -1., 1.));
    let uv = vec2(0.5 + azimuth * 0.15915494, 0.5 - altitude * 0.31830989);
    if mars.x > 0.5 { return vec4(ares(ray, uv), 1.); }
    let background = textureSampleLevel(stars, sky_sampler, uv, 0.).rgb;
    let phase = globals.time * 0.093;
    let ripple = sin(azimuth * 6. + phase + altitude * 2.3);
    let drift = 0.005 * ripple + 0.0023 * sin(azimuth * 17. - phase * 1.7);
    let height = altitude + 0.018 * sin(azimuth * 3. - phase) + 0.007 * ripple + 0.011 * sin(azimuth * 23. - phase * 0.65);
    let polar = vec2(uv.x + drift, 1. - clamp(height, 0.001, 0.999));
    let curtain = textureSampleLevel(atmosphere, sky_sampler, polar, 0.).rgb;
    let intensity = 0.55 + 0.12 * sin(phase * 1.6 + azimuth * 9.) + 0.075 * sin(phase * 2.1 - azimuth * 24.);
    let veil = smoothstep(0.27, 0.6, altitude) * vec3(1.42, 0.75, 1.32) + (1. - smoothstep(0.27, 0.6, altitude)) * vec3(0.9, 1.05, 1.04);
    let radiance = curtain * curtain * intensity * veil * smoothstep(0.065, 0.18, altitude);
    return vec4(background + radiance * (1. - background), 1.);
}
