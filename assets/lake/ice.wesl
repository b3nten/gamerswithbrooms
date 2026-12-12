import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::view};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var inclusions: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var tile_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var glaze: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(3) var reflection: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(4) var mirror_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(5) var<uniform> lines: vec4<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(6) var<uniform> lights: array<vec4<f32>, 7>;

@group(constants::MATERIAL_BIND_GROUP) @binding(7) var<uniform> mars: vec4<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(8) var irradiance: texture_2d<f32>;

fn band(distance: f32, radius: f32) -> f32 {
    let feather = max(fwidth(distance) * 0.52, 0.0018);
    return (1. - smoothstep(radius - feather, radius + feather, abs(distance))) * min(1., radius / feather);
}

fn paint(point: vec2<f32>, wear: f32, substrate: vec3<f32>) -> vec3<f32> {
    let mark = abs(point);
    let radius = distance(mark, vec2(0., lines.y));
    let grain = 0.94 + 0.11 * wear + 0.02 * sin(radius * 158. + point.x * 1.7);
    // Keep the pigment muted under the glaze, especially on the white rings.
    let pigment = 0.8 * grain;
    let blue = vec3(0.004, 0.082, 0.59) * pigment;
    let red = vec3(0.87, 0.012, 0.029) * pigment;
    let white = vec3(0.79, 0.89, 0.965) * pigment;
    let edge = max(mark.x - lines.x, mark.y - 22.85);
    let inside = 1. - smoothstep(0., 0.015, edge);
    var color = mix(substrate, white, band(radius, lines.z));
    color = mix(color, vec3(0.004, 0.018, 0.11), band(radius, lines.z - 0.038));
    color = mix(color, blue, band(radius, lines.z - 0.06));
    color = mix(color, white, band(radius, 1.219));
    color = mix(color, red, band(radius, 0.61));
    color = mix(color, white, band(radius, 0.1524));
    color *= 1. - 0.32 * max(band(radius - 1.219, 0.009), band(radius - 0.61, 0.01));
    let tees = max(band(mark.y - lines.y, 0.013), band(mark.y - lines.y - lines.z, 0.014));
    let axis = band(point.x, 0.012) * (1. - smoothstep(21.05, 21.07, mark.y));
    color = mix(color, vec3(0.012, 0.034, 0.065), inside * max(tees, axis));
    color = mix(color, red, inside * band(mark.y - lines.w, 0.051));
    color = mix(color, white, band(edge, 0.032));
    return mix(substrate, color, wear);
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let position = input.world_position.xyz;
    let point = position.xz;
    let delta = view.world_position - position;
    let ortho = view.clip_from_view[3][3] == 1.;
    let eye = select(normalize(delta), vec3(0., 1., 0.), ortho);
    let detail = textureSample(glaze, tile_sampler, point / 4.9).rgb;
    let base_layer = textureSample(inclusions, tile_sampler, point / 15.6).rgb;
    let frost = textureSample(glaze, tile_sampler, point.yx / 1.27).rgb;
    let scatter = detail.xy - 0.5 + (frost.xy - 0.5) * 0.35;
    let normal = normalize(vec3(scatter.x * 0.46, 1., scatter.y * 0.46));
    let refraction = refract(-eye, normal, 0.758);
    let travel = refraction.xz / max(0.23, -refraction.y);
    let depth = textureSample(inclusions, tile_sampler, (point + travel * 0.24) / 9.35).rgb;
    let bubbles = textureSample(inclusions, tile_sampler, (point - 0.034 * travel) / 3.38).rgb;
    let veins = textureSample(inclusions, tile_sampler, (point.yx + 0.108 * travel.yx) / 6.81).rgb;
    let grading = 0.46 * depth.r + 0.31 * base_layer.r + 0.23 * veins.r;
    let frostiness = smoothstep(0.19, 0.83, grading);
    let flecks = bubbles.b + detail.b * 0.39 + frost.b * 0.22;
    let faults = 0.24 * depth.g + 0.13 * veins.g + 0.07 * base_layer.g;
    let deep = mix(vec3(0.009, 0.033, 0.062), vec3(0.097, 0.217, 0.323), frostiness);
    let crystal = vec3(0.46, 0.68, 0.79) * (faults + 0.42 * max(0., flecks - 0.21) + 0.09 * base_layer.b);
    let pigment = point + scatter * 0.009;
    let house = band(distance(abs(pigment), vec2(0., lines.y)), lines.z);
    let surface = paint(pigment, clamp(0.996 + 0.09 * (grading - 0.5) - flecks * 0.135, 0.75, 1.), deep);
    let reflected = reflect(-eye, normal);
    let screen = input.position.xy / view.viewport.zw;
    let aspect = view.viewport.z / view.viewport.w;
    let projected = vec2(0.5 + (screen.x - 0.5) * aspect * 0.5625, 1. - screen.y);
    let distortion = scatter * vec2(0.088, 0.24) + (detail.b - 0.39) * 0.017;
    let uv = projected + distortion;
    // Average adjacent bilinear samples in both axes to soften moving silhouettes.
    let step_uv = vec2(0.5, 0.9) / vec2<f32>(textureDimensions(reflection));
    let mirror = 0.25 * (
        textureSample(reflection, mirror_sampler, uv + step_uv).rgb +
        textureSample(reflection, mirror_sampler, uv - step_uv).rgb +
        textureSample(reflection, mirror_sampler, uv + vec2(step_uv.x, -step_uv.y)).rgb +
        textureSample(reflection, mirror_sampler, uv + vec2(-step_uv.x, step_uv.y)).rgb
    );
    let fresnel = select(0.105 + 0.72 * pow(1. - clamp(dot(normal, eye), 0., 1.), 2.45), 0., ortho);
    let glaze_weight = 1. - 0.78 * house;
    var ambient = mix(surface + crystal * glaze_weight, mirror, fresnel * glaze_weight);
    if mars.w < -1.5 {
        let edge = max(abs(point.x) - lines.x, abs(point.y) - 22.85);
        let sand = smoothstep(0.14, 1.1, edge + (grading - 0.5) * 0.86 + 0.23 * flecks);
        let glint = max(0., dot(reflected, mars.xyz));
        let base = surface + (crystal + vec3(0.042,0.17,0.21)) * glaze_weight;
        let ice = mix(base, mirror * 1.24, fresnel * glaze_weight);
        let sun = vec3(1.,0.58,0.24) * (1.8 * pow(glint,485.) + 0.17 * pow(glint,38.));
        return vec4(mix(ice + sun * glaze_weight, vec3(0.56,0.34,0.17) * (0.7 + flecks), sand),1.);
    }
    if mars.w < -0.5 {
        let neon = mix(vec3(0.01, 0.48, 1.), vec3(1., 0.025, 0.24), smoothstep(-1., 1., point.x));
        let curb = exp(-2.4 * abs(abs(point.x) - 3.52));
        let pool = 0.5 + 0.5 * cos((point.y - 7.) * 0.4488);
        let spill = neon * (0.32 * curb + 0.095 * pool) * (0.86 + flecks);
        let base = surface + (spill + crystal + vec3(0.046, 0.053, 0.092)) * glaze_weight;
        return vec4(mix(base, mirror * 1.08, min(0.62, fresnel + 0.035) * glaze_weight), 1.);
    }
    if mars.w > 0.5 {
        // Silica streaks beneath the rind and bright brine in the pressure cracks.
        // The baked field spans the banks in world space. Keep paint legible in shadow.
        let field = textureSample(irradiance, tile_sampler, point / vec2(12., 56.) + 0.5).rgb;
        let bank = smoothstep(0.01, 0.7, field.g);
        let sunlit = field.r;
        let shore = max(abs(point.x) - lines.x, abs(point.y) - 22.85);
        let silt = smoothstep(0.18, 1.98, shore * 0.57 + bank * 1.38 + 1.33 * (grading - 0.5) + 0.18 * veins.g);
        let oxide = mix(vec3(0.18, 0.046, 0.024), vec3(0.78, 0.27, 0.092), depth.r);
        let brine = vec3(0.015, 0.59, 0.74) * (0.065 + faults * 1.9 + grading * grading * 0.29);
        let salt = vec3(0.67, 0.92, 1.) * (0.16 + flecks * 0.36) * (1. - abs(2. * silt - 1.));
        let bed = mix(surface + glaze_weight * (crystal + brine), oxide, silt * 0.84) + salt;
        let sun = mars.xyz;
        let spec = clamp(dot(reflected, sun), 0., 1.);
        let sparkle = vec3(1., 0.62, 0.31) * (1.46 * pow(spec, 690.) + 0.15 * pow(spec, 42.));
        let shade = mix(vec3(0.56, 0.76, 0.93), vec3(1.38, 1.09, 0.94), sunlit);
        let tint = mix(vec3(1.), shade, glaze_weight);
        let rime = vec3(0.56, 0.81, 0.89) * bank * (0.12 + faults + flecks * 0.52);
        let base = (bed + rime) * tint * (1. - bank * 0.51);
        let polish = fresnel * glaze_weight * (1. - 0.69 * silt);
        let beacon = vec3(0.07, 0.6, 1.) * field.b * (0.32 + faults);
        let gloss = mix(base, mirror, polish) + sparkle * glaze_weight * sunlit + beacon;
        let dust = (1. - exp(-0.005 * length(delta))) * (1. - house * 0.81);
        return vec4(mix(gloss, vec3(0.84, 0.38, 0.21), dust), 1.);
    }
    let moon = normalize(vec3(0.282, 0.225, -0.935));
    let glint = clamp(dot(reflected, moon), 0., 1.);
    ambient += glaze_weight * vec3(0.66, 0.84, 1.) * (0.29 * pow(glint, 720.) + 0.052 * pow(glint, 62.));
    var radiance = vec3(0.);
    var occlusion = 1.;
    for (var index = 0; index < 7; index++) {
        let source = lights[index];
        let offset = source.xyz - position;
        let range = max(0.01, dot(offset, offset));
        let direction = offset * inverseSqrt(range);
        let highlight = max(0., 1. - dot(reflected, direction));
        let specular = 0.041 / (0.0016 + 4.2 * highlight) + 0.059 / (0.038 + 2.3 * highlight);
        if index < 6 {
            let axis = normalize(vec3(0., 0., source.w) - source.xyz);
            let beam = smoothstep(0.64, 0.935, dot(-direction, axis));
            let falloff = 1. - smoothstep(33., 106., range);
            let pool = 0.16 / (1. + 0.14 * range);
            radiance += vec3(1., 0.853, 0.67) * beam * falloff * (specular / (5. + range) + pool);
            let contact = position.xz - (source.xz - axis.xz * 0.15);
            occlusion *= 1. - 0.88 * exp(-13. * dot(contact, contact));
        } else {
            let pool = 1.08 * direction.y / (0.4 + range * 0.84);
            radiance += vec3(1., 0.24, 0.043) * (specular / (6. + range * 0.66) + pool);
        }
    }
    ambient += radiance * glaze_weight * (0.83 + 1.35 * (frost.b - 0.39) + 0.8 * faults);
    ambient *= occlusion;
    let mist = (1. - exp(-0.006 * length(delta))) * (1. - house * 0.66);
    return vec4(mix(ambient, vec3(0.074, 0.145, 0.28), mist), 1.);
}
