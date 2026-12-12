import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var grit: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var tiles: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var dunes: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(3) var lightmap: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(4) var<uniform> sun: vec4<f32>;

fn firelight(p: vec3<f32>, pos: vec3<f32>, n: vec3<f32>) -> f32 {
    let v = pos - p;
    let d = dot(v,v);
    let flicker = 0.87 + 0.13 * sin(pos.z + globals.time * 8.);
    return flicker * (0.26 + max(0., dot(n,v) * inverseSqrt(d + 0.01))) / (0.42 + d*d*0.22);
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let p = input.world_position.xyz;
    let delta = view.world_position - p;
    let eye = select(normalize(delta),vec3(0.,1.,0.),view.clip_from_view[3][3]==1.);
    let n = normalize(input.world_normal);
    // Integral UV tile offsets distinguish surfaces without a separate draw.
    let material = floor(input.uv.x / 128. + 0.5);
    let metal = material < 0.5;
    let masonry = material == 1.;
    let sand = material == 3.;
    let uv = input.uv;
    let stone = textureSample(grit, tiles, uv);
    // Sand uses RGB in plan view. Project the fracture channel onto
    // rubble and plaster in their own UV frame at roughly 3 m per tile.
    let fracture_uv = uv * select(1.16,0.44,material == 4.);
    let ripples = textureSample(dunes, tiles, select(fracture_uv,p.xz*0.265,sand));
    let grime_uv = select(uv * vec2(0.41,0.26) + vec2(0.1,0.7),p.xz*1.87,sand);
    let grime = textureSample(grit, tiles, grime_uv);
    let field = textureSample(lightmap,tiles,clamp(p.xz / vec2(32.,64.) + 0.5,vec2(0.001),vec2(0.999))).rgb;
    let detail = select(stone,ripples,sand);
    let sunlit = select(input.color.a,field.r,sand);
    // Reconstruct the dominant-axis texture frame from the face normal.
    let top = abs(n.y) > max(abs(n.x),abs(n.z));
    let side = abs(n.x) > max(abs(n.y),abs(n.z));
    let du = select(vec3(1.,0.,0.),vec3(0.,0.,1.),side);
    let dv = select(vec3(0.,1.,0.),vec3(0.,0.,1.),top);
    let slope = (du * (detail.x - 0.5) + dv * (detail.y - 0.5));
    let grain = vec3(grime.x-0.5,0.,grime.y-0.5);
    let bump = normalize(n + slope * select(1.13,1.75,sand) + select(vec3(0.),grain*0.86,sand));
    let lambert = max(0., dot(bump,sun.xyz));
    let key = vec3(2.26,1.32,0.58) * sunlit * lambert;
    let fill = mix(vec3(0.14,0.087,0.067),vec3(0.26,0.355,0.56),0.56 + 0.44*n.y);
    var base = input.color.rgb * detail.b * detail.b;
    var shine = 0.;
    let facing = clamp(dot(eye,bump),0.,1.);
    let rim = pow(1. - facing,3.);
    if sand {
        let shore = max(abs(p.x)-2.72,abs(p.z)-23.28);
        let wet = 1. - smoothstep(0.,0.67,shore + 0.16*(grime.a-0.5));
        let crust = 1.-smoothstep(0.002,0.046,p.y+0.033*(grime.a-0.5));
        base *= vec3(1.,0.88,0.82) * (0.23 + 0.99*field.g) * clamp(field.b * 1.29 + 0.025,0.31,1.28);
        base *= (0.77 + 0.41*grime.a) * (1. - 0.46*wet);
        base *= 0.63 + 0.42*grime.b;
        base = mix(base,vec3(0.61,0.68,0.72),crust*wet*0.67);
        shine = wet*0.12;
    } else if metal {
        let rust = smoothstep(0.37,0.76,grime.a*0.6 + 0.4*(1.-detail.a));
        let tarnish = mix(vec3(0.067,0.03,0.014),vec3(0.021,0.034,0.038),grime.a);
        base = mix(base*vec3(0.71,0.82,0.88),tarnish,rust*0.72);
        shine = (1.-rust)*0.52;
        base += vec3(0.115,0.075,0.029)*smoothstep(0.38,0.81,bump.y + detail.a*0.33);
    } else if masonry {
        let bands = fract((p.y + grime.a*0.12)/3.);
        let soot = (1.-smoothstep(0.,0.35,bands))*smoothstep(0.22,0.71,stone.a);
        base *= (0.57+0.79*grime.a)*(1.-0.51*soot);
    } else {
        base *= 0.72 + 0.63*grime.a;
    }
    if masonry || material == 4. {
        let fracture = ripples.a - 126./255.;
        let exposure = smoothstep(0.21,0.57,grime.a);
        base *= 1. + exposure * clamp(fracture*2.3,-0.81,0.48);
        if material == 4. {
            // Pale blown sand collects on upward-facing broken edges.
            let dusting = smoothstep(0.54,0.93,bump.y)*smoothstep(0.29,0.67,stone.a);
            base = mix(base,vec3(0.45,0.292,0.143)*detail.b,dusting*0.32);
        }
    }
    let flame = firelight(p,vec3(-6.29,2.19,9.62),n)+firelight(p,vec3(8.12,1.51,-2.51),n)+firelight(p,vec3(-5.4,2.12,-16.64),n);
    let half_vec = normalize(sun.xyz+eye);
    let spec = pow(max(0.,dot(bump,half_vec)),42.) * sunlit;
    let sheen = shine * (vec3(0.12,0.22,0.34)*rim + vec3(1.,0.74,0.43)*spec);
    let color = base*(fill+key+vec3(6.,1.12,0.08)*flame) + sheen;
    let dist = length(delta);
    let dust = exp(-max(0.,p.y)*0.7) * (0.42+0.58*grime.a);
    let forward = pow(max(0.,dot(-eye,sun.xyz)),6.);
    // The dust hangs low. Preserve silhouette contrast above the roofline.
    let clear = smoothstep(3.,16.,p.y);
    let haze = 1.-exp(-dist*(0.0015+0.005*dust+dist*mix(0.00021,0.000087,clear)));
    let air = mix(vec3(0.28,0.303,0.35),vec3(1.21,0.55,0.196),forward);
    return vec4(mix(color,air,haze),1.);
}
