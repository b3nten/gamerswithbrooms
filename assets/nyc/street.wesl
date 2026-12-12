import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var atlas: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var atlas_sampler: sampler;

@group(constants::MATERIAL_BIND_GROUP) @binding(2) var district: texture_2d<f32>;

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let p = input.world_position.xyz;
    let n = normalize(input.world_normal);
    let mode = input.color.a * 8.;
    let texel = textureSample(atlas, atlas_sampler, input.uv).rgb;
    let sign = textureSample(district, atlas_sampler, input.uv).rgb;
    let tint = input.color.rgb * input.color.rgb;
    let dist = distance(view.world_position,p);
    let neon = mix(vec3(0.05,0.56,1.),vec3(1.,0.045,0.24),smoothstep(-1.,1.,p.x));
    let lamp = vec3(1.,0.71,0.37) * pow(0.5 - 0.5*cos(p.z*0.4488), 5.);
    let spill = neon * (0.52+0.34*cos(p.z*0.83)) + lamp;
    let key = max(0.,dot(n,normalize(vec3(-0.3,0.8,0.55))));
    var color = tint * (vec3(0.22,0.26,0.46) + key*0.58 + spill*0.78);
    let eye = normalize(view.world_position-p);
    let r = reflect(-eye,n);
    let reflected_uv = vec2(fract(0.27*r.x + 0.24*r.z + 0.05*p.z + 0.09*p.x),clamp(0.32+0.58*r.y,0.01,0.99));
    let city = textureSampleLevel(district,atlas_sampler,reflected_uv,2.).rgb;
    let rim = pow(1.-clamp(dot(n,eye),0.,1.),3.);
    if mode > 7.5 {
        color = sign * select(0.94,1.56,input.uv.y>0.5);
        color += sign*0.25*pow(0.5+0.5*cos(globals.time*1.5+input.uv.x*17.),6.);
    } else if mode > 4.5 {
        let spec = city * (0.055+0.28*rim) + 0.14*neon*rim;
        color = color * 0.70 + spec + 0.048*key*key;
        if mode < 5.5 {
            color = vec3(0.004,0.01,0.025) + spec*0.82;
        } else if mode > 6.5 {
            color = tint*(city*1.8 + 0.18*key + 0.12*spill);
        }
    } else if mode > 3.5 {
        let grain = fract(sin(dot(floor(p.xz*105.),vec2(17.7,67.3)))*4416.);
        // The same world-space texture drives puddles and breaks up reflected signs.
        let patch_uv = vec2(0.751,0.501) + fract(p.xz / 11.) * 0.248;
        let asphalt = textureSampleLevel(atlas,atlas_sampler,patch_uv,0.).rgb;
        let wetness = smoothstep(0.11,0.38,asphalt.r);
        let streak = wetness * (0.18+0.82*asphalt.g);
        let wet = textureSampleLevel(district,atlas_sampler,vec2(fract(r.z*0.51+p.x*0.088+grain*0.02+asphalt.g*0.05),0.5+0.38*abs(r.y)+0.08*grain),3.).rgb;
        color = color*(0.2+0.19*asphalt.b) + (spill*0.15+wet*0.63) * (0.055+streak) * (0.47+grain);
        if p.y > 0.1 {
            let joint = abs(fract(p.xz / vec2(1.54,2.))-0.5);
            color = color*0.35 + tint*(0.21+0.24*asphalt.r);
            color *= 1.-0.54*smoothstep(0.489,0.498,max(joint.x,joint.y));
        }
        let along = p.z - select(-1.,1.,p.x>0.)*1.5;
        let dz = min(abs(along+17.),min(abs(along-4.),abs(along-32.)));
        let shadow = max(abs(abs(p.x)-9.6)-1.02,dz-2.34);
        let cross = max(abs(abs(p.z)-43.)-1.02,abs(abs(p.x)-7.4)-2.34);
        color *= 0.015+0.985*smoothstep(-0.09,0.54,min(shadow,cross));
    } else if mode > 2.5 {
        color = tint * 2.25;
    } else if mode > 1.5 {
        let sweep = fract(input.uv.x*4. - globals.time*0.16 + floor(input.uv.y*4.)*0.27);
        color = texel * (1.2 + 0.58 * exp(-110.*(sweep-0.5)*(sweep-0.5)));
    } else if mode > 0.5 {
        color = texel + spill * 0.028;
    }
    if mode<0.5 || (mode>4.5 && mode<7.5) {
        color *= 0.09+0.91*smoothstep(0.,0.48,p.y);
        color += 0.012*city*key;
        let grit = fract(sin(dot(floor(p*360.),vec3(33.1,31.4,15.2)))*3123.);
        color *= 0.895+0.17*grit;
    }
    let fog = 1. - exp(-0.000105*dist*dist);
    return vec4(mix(color,vec3(0.05,0.053,0.117),fog*0.9),1.);
}
