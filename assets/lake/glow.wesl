import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{globals, view}};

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
    if source.w > 2.5 {
        // Looking down the column, resolve a rising core and dispersing
        // curls. Fade before reaching the ice so every stone stays visible.
        if view.clip_from_view[3][3] == 1. {
            let wind = vec2(0.075,0.028);
            let flow = local - wind * globals.time + input.world_position.xz*0.19;
            let swirl = noise(flow*4.6);
            let cloud = noise(flow*9. + swirl*1.7)*0.74 + noise(flow*22.)*0.26;
            let q = local - wind*2. + (swirl-0.5)*vec2(0.18,0.34);
            let density = exp(-dot(q,q)*6.2)*smoothstep(0.09,0.74,cloud);
            let clearance = smoothstep(2.6,4.3,abs(input.world_position.x));
            let heat = exp(-dot(local,local)*36.)*(0.7+cloud);
            let color = source.rgb*(1.5-cloud) + vec3(1.6,0.31,0.04)*heat;
            return vec4(color,clearance*0.58*density);
        }
        let h = 1. - input.uv.y;
        let flow = vec2(local.x * 3. - h * 4., h * 9. - globals.time * 0.56 + input.world_position.z * 0.27);
        let curl = noise(flow * 0.8);
        let cloud = noise(flow + 1.6 * curl) * 0.63 + noise(flow * 3.2 + curl) * 0.27 + noise(flow * 8.) * 0.1;
        let axis = local.x - h * 0.81 + (curl - 0.5) * (0.25 + h);
        let radius = 0.075 + h * 0.65;
        let opacity = smoothstep(0.05, 0.82, cloud + 0.34 - 0.57 * abs(axis) / radius);
        let fade = smoothstep(0., 0.06, h) * (1. - smoothstep(0.38, 1., h));
        let smoke = source.rgb * (1.6 - cloud) + vec3(0.54,0.23,0.09) * h * h;
        let heat = noise(flow * 4. + 2. * cloud + vec2(0., -globals.time * 1.8));
        let flicker = noise(flow * vec2(16., 8.) + 2. * heat - vec2(0., globals.time * 3.));
        let tongue = 1. - smoothstep(0.012, 0.064, h + abs(axis) * 0.52 - heat * 0.062 - flicker * 0.032);
        let flame = vec3(1.,0.14,0.008) * (1. + 2. * heat) + vec3(1.,0.7,0.15) * tongue * tongue;
        let fire = tongue * smoothstep(0.,0.025,h);
        return vec4(mix(smoke,flame,fire), max(fire, opacity * fade * 0.94));
    }
    if source.w > 1.5 {
        let air = globals.time;
        // In plan view the hot core sits above the vent. A second,
        // broader eddy disperses downwind instead of laying the whole
        // side profile of the steam column across the street.
        if view.clip_from_view[3][3] == 1. {
            let wind = vec2(0.27,0.09);
            let flow = local - wind*air + input.world_position.xz*0.31;
            let curl = noise(flow*3.7 + noise(flow*7.1));
            let swirl = local + (curl-0.5)*vec2(0.15,0.32);
            let tail = swirl - wind*1.23;
            let core = exp(-dot(swirl,swirl)*12.);
            let mist = exp(-dot(tail,tail)*3.1);
            let opacity = (core*0.12 + mist*0.106)*(0.25+curl);
            return vec4(source.rgb*opacity,opacity*0.58);
        }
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
