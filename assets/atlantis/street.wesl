import bevy_pbr::render::{
    forward_io::{Vertex, VertexOutput, decompress_vertex},
    mesh_view_bindings::{view, globals},
};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var atlas: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var atlas_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var district: texture_2d<f32>;

@vertex
fn vertex(input: Vertex) -> VertexOutput {
    let v = decompress_vertex(input, input.instance_index);
    var p = v.position;
    let mode = round(v.color.a * 16.);
    let t = globals.time;
    var uv = v.uv;
    var n = v.normal;
    if mode == 7. || mode == 8. {
        // Integer UVs encode the shoal centre. Fractions store local body coordinates.
        let anchor = floor(uv)-60.;
        uv = fract(uv);
        let side = mode==7. && round(v.color.a*255.)>=112.;
        if mode==8. {
            // Local metre coordinates, before scaling or orbit rotation.
            // Each wing flexes symmetrically. The tips lag the shoulders
            // and fold inward as the stroke steepens.
            let body = (uv-vec2(0.72,0.5))*10.;
            let size = 1.2+(round(v.color.a*255.)-124.)*0.06;
            let beat = t*(2.03-0.31*size)+anchor.y*0.47;
            let u = abs(body.y)/4.75;
            let phase = beat-1.48*u+0.29*body.x;
            let wave = sin(phase);
            let strength = 1.62*u*u;
            let slope = (3.24*u*wave-1.48*strength*cos(phase))*sign(body.y)/4.75;
            let aft = smoothstep(1.55,6.4,-body.x);
            p.y += size*(strength*wave-0.14*sin(beat)+aft*0.21*sin(beat+body.x));
            p.z += size*(0.58*aft*sin(beat+body.x*0.76)-0.34*sign(body.y)*u*u*u*wave*wave);
            // Transform the shading normal with the slope of the stroke.
            n = normalize(n-vec3(0.29*strength*cos(phase),0.,slope)*n.y);
        } else {
            let size = 0.24+(round(v.color.a*255.)-select(104.,112.,side))/7.;
            let along = (uv.x-0.58)*1.25;
            let centre = p.x-along*size;
            let phase = (8.6-2.7*size)*t + centre*4.1 + 3.25*along;
            let flex = smoothstep(-0.14,0.73,-along);
            p.y += 0.31*sin(0.92*t + 0.2*centre);
            p.z += size*0.205*flex*sin(phase);
            n = normalize(n-vec3(0.61*flex*cos(phase)*n.z,0.,0.));
        }
        let a = t * select(0.119,0.092,mode==8.);
        let major = select(10.8,13.4,side);
        let minor = select(5.3,7.4,side);
        let direction = select(sign(anchor.y),-sign(anchor.x),side);
        let axis = normalize(vec2(major*cos(a),direction*minor*sin(a)));
        let drift = vec2(major*sin(a),direction*minor*(1.-cos(a)));
        let forward = select(axis,vec2(-axis.y,axis.x),side);
        let basis = mat2x2<f32>(forward,vec2(-forward.y,forward.x));
        let centre = anchor+select(drift,vec2(-drift.y,drift.x),side);
        let swim = centre + basis*(p.xz-anchor);
        let turn = basis*n.xz;
        p = vec3(swim.x,p.y,swim.y);
        n = vec3(turn.x,n.y,turn.y);
        // Keep the perimeter schools on the seaward side of the panes.
        if side {
            p.x = sign(anchor.x)*max(7.8,p.x*sign(anchor.x));
        } else if abs(anchor.y)>28. {
            p.z = sign(anchor.y)*max(28.6,p.z*sign(anchor.y));
        } else {
            p.y = max(p.y,8.97);
        }
    } else if mode == 9. && v.color.a*255.>143.5 {
        // Adjacent ribbons sample the same travelling current. Sway
        // increases from the anchored roots to the flexible tips.
        let h = clamp((v.color.a*255.-144.)/7.,0.,1.);
        let phase = t*0.83 + p.x*0.39 - p.z*0.48 - h*1.76;
        let flow = vec2(0.15*cos(phase*0.73),0.36*sin(phase)+0.085*sin(phase*2.3));
        p += vec3(flow.x,-0.25*dot(flow,flow),flow.y)*h*h;
    } else if mode == 11. {
        p -= vec3(v.uv*0.01,0.);
        let seed = p.z + p.x*3.7;
        let size = 0.046+0.024*sin(seed*12.+0.9*t);
        p += vec3(0.5*sin(t*0.7+seed),0.83*cos(seed+0.38*t),0.25*cos(t+seed));
        p += (view.world_from_view[0].xyz*(v.uv.x-0.5)
             +view.world_from_view[1].xyz*(v.uv.y-0.5))*size;
    }
    var output: VertexOutput;
    output.position = view.clip_from_world * vec4(p,1.);
    output.world_position = vec4(p,1.);
    output.world_normal = n;
    output.color = v.color;
    output.uv = uv;
    return output;
}

// The left 768x768 of the blue and alpha channels contain the water surface
// and the corresponding ray density on a plane below it, respectively.
fn water(uv: vec2<f32>, lod: f32) -> vec4<f32> {
    return textureSampleLevel(district,atlas_sampler,fract(uv)*vec2(0.375,1.),lod);
}

fn azimuth(v: vec2<f32>) -> f32 {
    return fract(0.5 + atan2(v.x,-v.y)*0.15915494);
}

fn ocean(ray: vec3<f32>, sun: vec3<f32>, t: f32) -> vec3<f32> {
    let y = ray.y;
    let horizon = textureSampleLevel(district,atlas_sampler,vec2(azimuth(ray.xz),0.47-0.72*y),0.).r;

    // In perspective the shafts are radial about the refracted sun.
    let slope = ray.xz - sun.xz*(y/sun.y);
    let bearing = azimuth(slope);
    let shaft = textureSampleLevel(district,atlas_sampler,
        vec2(fract(bearing + 0.004*sin(0.37*t + bearing*31.416)),0.47-0.4*y),0.).g;
    let scattering = max(0.,dot(ray,sun));
    let glow = pow(scattering,5.);
    let shallow = smoothstep(-0.64,0.92,y);
    let deep = vec3(0.001,0.013,0.053);
    let open = mix(vec3(0.002,0.025,0.12),vec3(0.007,0.359,0.66),shallow);
    let mist = (0.136+0.864*horizon)*(1.+glow*0.6);
    let beam = (0.08 + 0.92*shallow)*(0.28+0.72*horizon)*shaft;
    var color = deep + open*mist + vec3(0.12,0.84,1.)*beam*(0.96+1.22*glow);

    if y>0.16 {
        let uv = ray.xz*(0.57/y);
        let lod = clamp(1.-y*1.6,0.,2.);
        let swell = water(uv*0.34 + t*vec2(0.005,0.012),lod).b;
        let ripple = water(uv+vec2(-0.013*t,0.014*swell),lod);
        let foam = smoothstep(0.16,0.81,y)*(0.2+0.8*glow);
        let gleam = ripple.b*1.3 + 0.4*swell + ripple.a;
        color += vec3(0.31,0.94,1.)*foam*gleam;
        color += vec3(0.82,1.,0.94)*pow(scattering,62.)*(gleam*3.9 + 0.4);
    }
    // Reflected highlights from the gallery lamps in the curved glazing.
    let eye = view.world_position;
    let radial = eye.xy - vec2(0.,2.);
    let a = dot(ray.xy,ray.xy);
    let b = dot(radial,ray.xy);
    let ac = a*(dot(radial,radial)-43.56);
    let hit = eye + ray*((sqrt(max(0.,b*b-ac))-b)/max(0.001,a));
    if abs(hit.z)<28. && hit.y>2. && eye.y<8. && abs(eye.x)<6.5 {
        let normal = vec3(normalize(hit.xy-vec2(0.,2.)),0.);
        let r = reflect(ray,normal);
        let lamp = hit + r*((hit.y-1.15)/max(-r.y,0.05));
        let d = vec2(abs(lamp.x)-5.15,fract(lamp.z/8.+0.5)*8.-4.);
        let shine = 0.019/(0.052+dot(d,d));
        let arch = abs(fract(hit.z/8.+0.5)-0.5);
        color += vec3(1.,0.74,0.42)*shine + vec3(0.065,0.31,0.36)*exp(-21.*arch);
    }
    return color;
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let mode = round(input.color.a * 16.);
    let p = input.world_position.xyz;
    // Take derivatives before any discard or non-uniform branch.
    let px = dpdx(p);
    let py = dpdy(p);
    let tx = dpdx(input.uv);
    let ty = dpdy(input.uv);
    let delta = p-view.world_position;
    let dist = length(delta);
    let ray = normalize(delta);
    let sun = normalize(vec3(0.29,0.73,-0.61));
    let t = globals.time;
    let tint = input.color.rgb*input.color.rgb;
    if mode == 10. {
        if ray.y < -0.46 {
            let point = view.world_position.xz-ray.xz*((view.world_position.y+9.)/ray.y);
            let bed = select(point,p.xz,view.world_from_view[2].y>0.99);
            let sand = water(bed*0.056+t*vec2(0.004,0.008),0.);
            let bed_light = vec3(0.018,0.146,0.196)*(0.24+0.29*sand.b+0.68*sand.a);
            // The House view sees only the seabed. Skip sky projections and
            // the reflection calculation where they have zero contribution.
            if ray.y<=-0.92 { return vec4(bed_light,1.); }
            return vec4(mix(ocean(ray,sun,t),bed_light,smoothstep(0.46,0.92,-ray.y)),1.);
        }
        return vec4(ocean(ray,sun,t),1.);
    }
    // Both house cameras need the cutaway. The shorter match view
    // sits below nine metres, inside the top of the arches.
    if view.clip_from_view[3][3]==1. && view.world_from_view[2].y>0.81 {
        if (mode<4.5 && p.y>3.) || mode==7. || mode==8. || mode==11. { discard; }
    }
    if mode == 11. {
        let d = length(input.uv-0.5);
        if d>0.46 { discard; }
        return vec4(tint*vec3(0.78,1.25,1.62)*(1.36-d*2.),1.);
    }

    var n = normalize(input.world_normal);
    let lod = clamp(log2(max(1.,dist*0.113)),0.,3.);
    let stamp = textureSampleLevel(atlas,atlas_sampler,input.uv,lod);
    var albedo = stamp.rgb*tint;
    if mode==9. { albedo = stamp.rrr*tint; }
    var oxide = 0.;
    if mode<1.5 || mode==5. {
        // Rebuild the local tangent frame, including reversed faces. Fade
        // slope detail on narrow rails and distant mouldings to avoid shimmer.
        let orient = sign(tx.x*ty.y-tx.y*ty.x);
        let u = (px*ty.y-py*tx.y)*orient;
        let v = (py*tx.x-px*ty.x)*orient;
        let tangent = u*inverseSqrt(max(1e-18,dot(u,u)));
        let bitangent = v*inverseSqrt(max(1e-18,dot(v,v)));
        let footprint = max(dot(tx,tx),dot(ty,ty));
        let fade = 1.-smoothstep(0.00004,0.003,footprint);
        let slope = (stamp.gb*2.-1.)*fade*select(1.,0.66,mode==1.);
        n = normalize(n+tangent*slope.x+bitangent*slope.y);
        albedo = stamp.rrr*tint;
        if mode==1. {
            oxide = stamp.a*0.48;
            albedo = mix(albedo,vec3(0.024,0.153,0.137),oxide);
        } else {
            albedo *= mix(vec3(1.),vec3(0.62,0.88,0.82),stamp.a);
        }
    }
    let key = max(0.,dot(n,sun));
    let reflected = reflect(ray,n);
    let rim = pow(1.-clamp(dot(-ray,n),0.,1.),3.);
    if mode == 7. {
        let body = (input.uv-vec2(0.58,0.5))*vec2(1.25,0.5);
        let eye = length(body-vec2(0.292,0.041));
        let flank = 1.-smoothstep(0.006,0.033,abs(body.y-0.024));
        let gold = vec3(1.,0.64,0.23);
        let stripe = mix(tint,tint*0.44+vec3(0.32,0.56,0.62),flank);
        albedo = mix(stripe,gold,1.-smoothstep(0.038,0.056,eye));
        albedo *= 0.031+0.969*smoothstep(0.018,0.034,eye);
    }
    if mode == 8. {
        let body = (input.uv-vec2(0.72,0.5))*10.;
        let span = abs(body.y);
        let ventral = smoothstep(0.32,0.38,input.color.r);
        let edge = smoothstep(2.35,4.69,span);
        // Five pairs of curved gill slits follow the underside of the
        // actual surface instead of intersecting it with floating rods.
        let channel = body.x + 0.29*(span-0.38)*(span-0.38);
        let band = smoothstep(0.29,0.51,span)*(1.-smoothstep(0.86,1.18,span));
        let arcs = abs(fract((channel-0.03)/0.174)-0.5);
        let gills = band*(1.-smoothstep(0.045,0.195,arcs))*step(0.03,channel)*step(channel,0.9);
        let freckle = body*5.5 + vec2(sin(body.y*5.),cos(body.x*7.))*0.28;
        let spots = (1.-smoothstep(0.06,0.19,length(fract(freckle)-0.5))) *
            smoothstep(0.58,0.89,fract(dot(floor(freckle),vec2(0.72,0.31))));
        let mask = 1.-smoothstep(0.89,2.34,span);
        let belly = mix(vec3(0.64,0.78,0.76),vec3(0.054,0.16,0.215),edge);
        let back = tint*vec3(0.62,0.71,0.89) + vec3(0.006,0.016,0.029);
        let mouth = smoothstep(1.21,1.29,body.x+span*span*0.31)*(1.-smoothstep(0.41,0.59,span));
        let underside = belly*(1.-0.88*gills)*(1.-0.52*spots*mask)*(1.-0.96*mouth);
        albedo = mix(back,underside,ventral);
    }
    if mode==6. && stamp.a<0.35 { discard; }
    let warm = vec3(1.,0.48,0.135);
    let blue = vec3(0.092,0.81,1.);
    let fog = vec3(0.002,0.096,0.218) + vec3(0.008,0.224,0.31)*max(0.,ray.y);
    let exterior = mode>4.5;
    let attenuation = select(0.0037,0.019,exterior);
    let transmission = exp(-attenuation*dist);

    var color = albedo;
    if mode == 3. {
        color *= warm*6.7;
    } else if mode == 4. {
        color *= blue*4.7;
    } else {
        // Project two drifting refracted wave fields through the glass.
        let uv = (p.xz - p.y*(sun.xz/sun.y))*0.064;
        let wave = water(uv + vec2(t*0.015,t*0.009),lod);
        let echo = water(uv.yx*0.73 + vec2(-t*0.009,0.013*wave.b),lod);
        let caustic = min(wave.a,echo.a)*3.4 + wave.a*0.64 + echo.a*0.37;
        let ceiling = vec3(0.39,0.91,1.)*(key*1.4 + caustic*(0.59+2.*key));
        let sky = vec3(0.138,0.3,0.42)*(1.+0.58*n.y);
        let spec = pow(max(0.,dot(reflected,sun)),42.);
        if exterior {
            color = albedo*(sky + ceiling + 0.21);
            if mode==6. {
                color = albedo/stamp.a*(vec3(1.11,0.92,0.96)+ceiling*0.61);
                color *= 0.32+0.79*smoothstep(-1.,3.8,p.y);
            } else if mode==7. || mode==8. {
                color = albedo*(sky+ceiling+0.48) + blue*(spec+rim*0.12);
            }
        } else {
            let dx = abs(p.x)-5.15;
            let dz = (fract(p.z*0.125+0.5)-0.5)*8.;
            let offset = vec3(dx,p.y-1.15,dz);
            let lamp = warm*1.86/(0.49 + dot(offset,offset));
            let glint = pow(max(0.,dot(reflected,normalize(-offset*vec3(sign(p.x),1.,1.)))),27.);
            let lit = sky+ceiling+lamp+0.083;
            color = albedo*lit + lamp*glint*0.39 + blue*(0.051*rim+0.17*spec);
            if mode==1. {
                let gleam = exp(-19.*abs(reflected.y-0.3));
                let gold = vec3(1.,0.59,0.26);
                color = albedo*(lit*0.65+0.12) + gold*(1.-oxide)*(0.065+0.31*rim+2.4*spec+0.54*gleam)
                        + lamp*(glint+0.12) + blue*rim*0.11;
            } else if mode==2. {
                let wet = 0.21 + stamp.g*0.74;
                let path = 1./(1.+17.*dx*dx+1.3*abs(dz));
                color += wet*(path*warm*0.71 + vec3(0.037,0.18,0.28)*rim + lamp*glint);
                color *= (0.31 + 0.69*smoothstep(0.2,0.54,length(offset.xz)))*(0.38 + 0.41*smoothstep(0.,0.49,abs(abs(p.x)-6.34)));
            }
        }
    }
    return vec4(mix(fog,color,transmission),1.);
}
