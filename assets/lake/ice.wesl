import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var inclusions: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var tile_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var glaze: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(3) var reflection: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(4) var mirror_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(5) var<uniform> lines: vec4<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(6) var<uniform> lights: array<vec4<f32>, 7>;

@group(constants::MATERIAL_BIND_GROUP) @binding(7) var<uniform> mars: vec4<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(8) var irradiance: texture_2d<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(9) var<uniform> strokes: array<vec4<f32>, 17>;

// Restrict the distance tests to the broom's recent footprint. Combine
// overlapping passes by maximum so a stationary pad never blows out the ice.
fn polish(point: vec2<f32>, grain: f32) -> vec2<f32> {
    let box = strokes[0];
    var value = vec2(0.);
    if all(point >= box.xy) && all(point <= box.zw) {
        for (var i = 1; i <= 16; i++) {
            let segment = strokes[i];
            let dir = segment.zw - segment.xy;
            let offset = point - segment.xy;
            let t = clamp(dot(offset,dir)/max(0.000001,dot(dir,dir)),0.,1.);
            let d = length(offset-dir*t)+(grain-.4)*.021;
            let age = (f32(i)-t)/16.;
            let strength = 1.-smoothstep(.07,1.,age);
            let swept = 1.-smoothstep(.056,.113,d);
            let rim = 1.-smoothstep(.002,.026,abs(d-.102));
            value = max(value,vec2(swept,rim)*strength);
        }
    }
    return value;
}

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
    let detail = textureSample(glaze, tile_sampler, point / 3.07).rgb;
    let base_layer = textureSample(inclusions, tile_sampler, point / 15.6).rgb;
    let frost = textureSample(glaze, tile_sampler, point.yx / 0.89).rgb;
    let trail = polish(point, frost.b);
    let scatter = (detail.xy - 0.5 + (frost.xy - 0.5) * 0.35) * (1.-.69*trail.x);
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
    // Fine cuts catch more sky at grazing angles. The deeper fractures
    // refract separately and keep their blue edges under the polished rind.
    let cuts = max(0., flecks - 0.23) * (0.34 + 0.26 * (1. - eye.y));
    let powder = vec3(.36,.59,.72)*trail.y*(1.-trail.x)*(.065+.23*frost.b);
    let crystal = powder + vec3(0.32, 0.67, 0.84) * faults + vec3(0.66, 0.81, 0.89) * (cuts*(1.-.66*trail.x) + 0.1 * base_layer.b);
    let pigment = point + scatter * 0.009;
    let house = band(distance(abs(pigment), vec2(0., lines.y)), lines.z);
    let surface = paint(pigment, clamp(0.996 + 0.09 * (grading - 0.5) - flecks * 0.135, 0.75, 1.), deep);
    let reflected = reflect(-eye, normal);
    let screen = input.position.xy / view.viewport.zw;
    let aspect = view.viewport.z / view.viewport.w;
    let mirror_size = vec2<f32>(textureDimensions(reflection));
    let horizontal = mirror_size.y / mirror_size.x;
    let projected = vec2(0.5 + (screen.x - 0.5) * aspect * horizontal, 1. - screen.y);
    let distortion = scatter * vec2(0.088, 0.24) + (detail.b - 0.39) * 0.017;
    let uv = projected + distortion * vec2(horizontal / 0.5625, 1.);
    // The overhead camera has no mirror pass. Avoid sampling a stale target.
    var mirror = vec3(0.);
    if !ortho {
        let step_uv = vec2(0.5, 0.9) / mirror_size;
        mirror = 0.25 * (
            textureSampleLevel(reflection, mirror_sampler, uv + step_uv, 0.).rgb +
            textureSampleLevel(reflection, mirror_sampler, uv - step_uv, 0.).rgb +
            textureSampleLevel(reflection, mirror_sampler, uv + vec2(step_uv.x, -step_uv.y), 0.).rgb +
            textureSampleLevel(reflection, mirror_sampler, uv + vec2(-step_uv.x, step_uv.y), 0.).rgb
        );
    }
    let fresnel = select(0.105 + .19*trail.x + 0.72 * pow(1. - clamp(dot(normal, eye), 0., 1.), 2.45), 0., ortho);
    let glaze_weight = 1. - 0.78 * house;
    var ambient = mix(surface + crystal * glaze_weight, mirror, fresnel * glaze_weight);
    if mars.w < -6.5 {
        let edge = max(abs(point.x)-lines.x,abs(point.y)-22.85);
        let bank = smoothstep(-.14,.95,edge+.52*(grading-.5)+.08*flecks);
        let seam = smoothstep(.07,.26,faults+.086*grading);
        let chill = vec3(.008,.12,.185)*(.68+grading)+vec3(.07,.57,.77)*seam;
        let heat = vec3(.74,.14,.035)*bank*(.27+flecks+.09*sin(point.y+globals.time));
        let base = surface+(chill+heat+crystal)*glaze_weight;
        return vec4(mix(base,mirror*1.17,fresnel*glaze_weight),1.);
    }
    if mars.w < -5.5 {
        // Cross two periodic refraction bakes with opposite currents.
        let t = globals.time;
        let drift = vec2(0.011,0.016)*t;
        let focus = textureSample(irradiance,tile_sampler,point/6.65+drift).rgb;
        let wave = textureSample(irradiance,tile_sampler,point.yx/8.03-drift*0.76+(focus.gb-0.5)*0.07).r;
        let glimmer = (focus.r + wave) * (0.66+0.34*sin(point.y*0.81+t*0.6));
        let rim = exp(-2.9*abs(abs(point.x)-3.34));
        let bed = crystal + vec3(0.001,0.081,0.125) + vec3(0.086,0.64,0.79)*(0.39*glimmer+rim*0.36);
        let base = surface + bed*glaze_weight;
        return vec4(mix(base,mirror*1.19,fresnel*glaze_weight),1.);
    }
    if mars.w < -4.5 {
        let uv_light = clamp(point/vec2(7.,48.)+0.5,vec2(0.003),vec2(0.997));
        let sunlight = textureSample(irradiance,tile_sampler,uv_light).r;
        let shade = mix(vec3(0.52,0.69,0.97),vec3(1.41,1.08,0.78),sunlight);
        let fire = pow(clamp(dot(reflected,mars.xyz),0.,1.),230.) * sunlight;
        let bed = crystal + vec3(0.08,0.129,0.139) + vec3(2.,1.28,0.56)*fire;
        let base = (surface+bed*glaze_weight)*mix(vec3(1.),shade,glaze_weight);
        return vec4(mix(base,mirror*1.16,fresnel*glaze_weight),1.);
    }
    if mars.w < -3.5 {
        let edge = max(abs(point.x)-lines.x,abs(point.y)-22.85);
        let bank = smoothstep(0.04,0.91,edge + 0.77*(grading-0.5) + 0.21*flecks);
        let glacial = vec3(0.058,0.255,0.37) * (0.54+grading) + crystal * 1.55;
        let rim = vec3(0.58,0.78,0.96) * bank * (0.44 + flecks + faults);
        let sun = pow(clamp(dot(reflected,mars.xyz),0.,1.),340.);
        let base = surface + (glacial + rim + vec3(1.8,1.6,1.3)*sun)*glaze_weight;
        return vec4(mix(base,mirror*1.23,fresnel*glaze_weight),1.);
    }
    if mars.w < -2.5 {
        let bank = exp(-2.4 * abs(abs(point.x) - 3.2));
        let light = vec3(0.96,0.265,0.049) * bank * (0.16+0.32*flecks);
        let base = surface + (crystal + vec3(0.043,0.021,0.052) + light)*glaze_weight;
        return vec4(mix(base, mirror*1.23, fresnel*glaze_weight),1.);
    }
    if mars.w < -1.5 {
        let edge = max(abs(point.x) - lines.x, abs(point.y) - 22.85);
        let light = textureSample(irradiance,tile_sampler,point / vec2(32.,64.) + 0.5).r;
        let sand = smoothstep(0.14, 1.1, edge + (grading - 0.5) * 0.86 + 0.23 * flecks);
        let glint = max(0., dot(reflected, mars.xyz));
        let salt = smoothstep(-0.18,0.62,edge+(grading-0.5)*0.5) * (0.19+2.6*faults+flecks);
        let shade = mix(vec3(0.42,0.65,0.86),vec3(1.16,1.13,1.03),light);
        let bed = crystal + vec3(0.016,0.102,0.13) + vec3(0.39,0.52,0.58)*salt;
        let base = (surface + bed * glaze_weight) * mix(vec3(1.),shade,glaze_weight);
        let ice = mix(base, mirror * 1.24, fresnel * glaze_weight);
        let sun = vec3(1.,0.58,0.24) * (1.8 * pow(glint,485.) + 0.17 * pow(glint,38.));
        return vec4(mix(ice + sun * light * glaze_weight, vec3(0.56,0.34,0.17) * (0.7 + flecks), sand),1.);
    }
    if mars.w < -0.5 {
        let boards = mix(vec3(0.12, 0.34, 0.56), vec3(0.74, 0.37, 0.13), smoothstep(-1., 1., point.x));
        let curb = exp(-2.4 * abs(abs(point.x) - 3.52));
        let pool = 0.5 + 0.5 * cos((point.y - 7.) * 0.4488);
        let spill = boards * (0.25 * curb + 0.062 * pool) * (0.86 + flecks);
        let base = surface + (spill + crystal + vec3(0.018, 0.037, 0.065)) * glaze_weight;
        return vec4(mix(base, mirror * 1.08, select(min(0.74, fresnel + 0.035),0.,ortho) * glaze_weight), 1.);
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
