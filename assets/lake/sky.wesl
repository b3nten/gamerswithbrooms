import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var stars: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var sky_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var atmosphere: texture_2d<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(3) var<uniform> mars: vec4<f32>;

fn ares(ray: vec3<f32>, uv: vec2<f32>) -> vec3<f32> {
    let sun = mars.xyz;
    let horizon = vec3(1.29, 0.385, 0.17);
    let height = max(0., ray.y);
    let haze = exp(-8.1 * height);
    let sunset = mix(vec3(0.017, 0.012, 0.046), vec3(0.18, 0.068, 0.12), exp(-4.6 * height));
    let wind = globals.time * 0.0015;
    let field = textureSampleLevel(stars, sky_sampler, uv * vec2(4., 2.), 0.).g;
    let streaks = textureSampleLevel(stars, sky_sampler, uv * vec2(2., 7.) + vec2(wind, 0.), 0.).r;
    let drift = textureSampleLevel(stars, sky_sampler, uv * vec2(4., 13.) + vec2(2.7 * wind, 0.), 0.).r;
    let dust = smoothstep(0.46, 1., streaks * 0.69 + drift * 0.31) * exp(-3. * height);
    var sky = mix(sunset, horizon, haze) + vec3(0.52, 0.25, 0.13) * dust;
    sky += vec3(0.68, 0.77, 1.) * field * smoothstep(0.16, 0.88, height);
    let angle = distance(ray, sun);
    sky += vec3(1., 0.72, 0.46) * (0.008 / (0.0025 + angle * angle) + 5. * (1. - smoothstep(0.019, 0.022, angle)));

    // Resolve the globe in a tangent frame so it stays round as the camera pans.
    let axis = normalize(vec3(0.073, 0.147, -1.));
    let east = normalize(cross(axis, vec3(0., 1., 0.)));
    let north = cross(east, axis);
    let disc = vec2(dot(ray, east), dot(ray, north)) / 0.061;
    let radius = length(disc);
    let normal = vec3(disc, sqrt(max(0., 1. - radius * radius)));
    let incidence = dot(normal, normalize(vec3(dot(sun, east), dot(sun, north), 0.26)));
    let day = smoothstep(-0.12, 0.22, incidence);
    let light = max(incidence, 0.);
    let globe = textureSampleLevel(atmosphere, sky_sampler, clamp(0.5 + disc * vec2(0.5, -0.5), vec2(0.002), vec2(0.998)), 0.).rgb;
    let rim = pow(1. - normal.z, 2.3);
    let terra = globe * (0.032 + 0.19 * day + light * 1.86) + vec3(0.08, 0.35, 0.96) * rim * (0.21 + 1.6 * day);
    let facing = max(0., dot(axis, ray));
    let halo = vec3(0.14, 0.35, 0.69) * exp(-8. * abs(radius - 1.)) * facing * (0.24 + day);
    return mix(sky, terra + sky * 0.105, facing * (1. - smoothstep(0.981, 1.01, radius))) + halo;
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let incoming = normalize(input.world_position.xyz - view.world_position);
    let glass = mars.w > 1.5;
    let normal = normalize(input.world_normal);
    let ray = select(incoming, reflect(incoming, normal), glass);
    let azimuth = atan2(ray.x, -ray.z);
    let altitude = asin(clamp(ray.y, -1., 1.));
    let uv = vec2(0.5 + azimuth * 0.15915494, 0.5 - altitude * 0.31830989);
    if mars.w < -1.5 {
        let wind = vec2(globals.time * 0.001, 0.);
        let cloud = textureSampleLevel(stars, sky_sampler, uv * vec2(3.,6.) + wind, 0.).r;
        let wisps = textureSampleLevel(stars, sky_sampler, uv * vec2(9.,24.) + wind, 0.).r;
        let d = distance(ray, mars.xyz);
        let dust = vec3(1.4,0.77,0.39);
        let sky = mix(dust, vec3(0.095,0.26,0.42), smoothstep(-0.09,0.74,ray.y + cloud * 0.19 - 0.1));
        let light = vec3(1.,0.69,0.32) * (0.14 / (d + 0.03) + 12. * (1. - smoothstep(0.023,0.026,d)));
        return vec4(sky + light + vec3(0.46,0.32,0.22) * smoothstep(0.51,0.87,cloud * 0.75 + wisps * 0.25),1.);
    }
    if glass {
        let fresnel = pow(1. - clamp(abs(dot(incoming, normal)), 0., 1.), 3.);
        let skyline = 0.13 + 0.04 * sin(azimuth * 13.) + 0.017 * sin(azimuth * 29.);
        let panes = mix(vec3(0.115, 0.053, 0.047), ares(ray, uv), smoothstep(skyline - 0.024, skyline + 0.024, altitude));
        let coating = vec3(0.018, 0.092, 0.15) * (0.6 + normal.y);
        return vec4(coating + panes * (0.44 + 0.56 * fresnel), 1.);
    }
    if mars.w > 0.5 { return vec4(ares(ray, uv), 1.); }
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
