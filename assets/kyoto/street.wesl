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
    if v.color.a > .94 {
        // The flock crosses the valley once a minute. Keep the wrist
        // attached to the moving elbow even when the primaries lag behind.
        let slot = v.uv.x;
        let row = floor((slot+1.)*.5);
        let side = select(-1.,1.,fract(slot*.5)>.25);
        let t = globals.time;
        let phase = t*(7.4+.14*slot) + slot*2.23;
        let stroke = .66+.34*sin(t*1.42+slot);
        let base = vec3(16.,19.6,-54.);
        var local = p-base;
        if v.uv.y > .5 {
            let inner = .16+.69*stroke*sin(phase);
            let outer = inner-.22+.44*stroke*sin(phase-1.37);
            let span = abs(local.z);
            let root = min(span,.68);
            let tip = max(span-.68,0.);
            local.z = sign(local.z)*(root*cos(inner)+tip*cos(outer));
            local.y += root*sin(inner)+tip*sin(outer);
        }
        let travel = (fract((t+19.36)/60.)-.5)*288.;
        let anchor = base+vec3(-travel+row*2.65,
            1.65+.73*side*row+.22*sin(.92*t+slot)-.073*sin(phase),
            .28*travel+side*row*2.2);
        let size = 1.-smoothstep(66.,82.,abs(travel));
        p = anchor+size*vec3(.963*local.x+.27*local.z,local.y,.963*local.z-.27*local.x);
    } else if v.color.a > 0.81 {
        // Detached leaves turn and flutter down into the stone walk.
        let corner = (v.uv - vec2(0.505,0.995)) / vec2(0.49,-0.49);
        // Quantise after undoing the seed quad so its corners cannot
        // wrap to different heights on the same frame.
        let seed = round((p-vec3(corner*0.01,0.))*256.)/256.;
        let time = globals.time;
        let phase = seed.z*2.3+seed.x;
        let cycle = time*(0.074+0.019*sin(phase))+seed.y*0.1;
        let age = fract(cycle);
        let drop = floor(cycle);
        let h = max(0.,9.8-11.4*age);
        let airborne = smoothstep(0.,0.45,h);
        let size = (0.169+0.046*cos(phase))*smoothstep(0.,0.06,age)*(1.-smoothstep(0.94,1.,age));
        let wind = vec2(0.53*sin(time+phase)+0.69*cos(0.51*time+phase),0.37*cos(2.*time+phase));
        let bank = sign(seed.x);
        // Each leaf settles at a fixed point on the path between lamps.
        let end_x = bank*(5.32+0.48*cos(phase+drop));
        let end_z = 44.*(fract(seed.z/44.+drop*0.38197)-0.5);
        let x = mix(end_x,seed.x+wind.x,smoothstep(0.,5.,h));
        let z = end_z+wind.y*airborne-0.31*h;
        let pivot = vec3(bank*max(3.01,abs(x)),h+0.051,z);
        let yaw = phase+drop+airborne*(h*1.41+0.72*sin(time*2.1+phase));
        let roll = airborne*(h*1.8+0.76*cos(3.5*time+phase));
        let across = vec3(cos(yaw),0.,sin(yaw));
        let along = vec3(sin(yaw)*cos(roll),sin(roll),-cos(yaw)*cos(roll));
        let d = (corner-0.5)*size;
        p = pivot + d.x*across + d.y*along;
    } else if v.color.a > 0.68 {
        let gust = globals.time*1.16+0.44*p.z+p.y*0.72;
        let weight = smoothstep(2.4,8.,p.y);
        p.x += (0.091*sin(gust)+0.033*cos(2.13*gust+p.x))*weight;
        p.y += 0.041*weight*sin(2.4*gust+0.72*p.x);
    }
    if v.color.a > 0.56 && v.color.a < 0.68 && abs(p.x)<7. && abs(p.z)<25. {
        let free = clamp((3.19-p.y)*0.47,0.,1.);
        let wind = 0.19*sin(3.7*p.y+p.z+globals.time*2.6)+0.06*sin(7.*p.y-globals.time*3.9);
        p.x += sign(p.x)*free*(0.29+wind);
        p.z += free*0.08*sin(1.9*p.y+globals.time*3.1);
    }
    var output: VertexOutput;
    output.position = view.clip_from_world * vec4(p,1.);
    output.world_position = vec4(p,1.);
    output.world_normal = v.normal;
    output.color = v.color;
    output.uv = v.uv;
    return output;
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let p = input.world_position.xyz;
    let eye = view.world_position - p;
    let dist = length(eye);
    let n = normalize(input.world_normal);
    let mode = input.color.a * 8.;
    let uv = input.uv;
    let tint = input.color.rgb * input.color.rgb;
    let bark = mode>0.12 && mode<0.38;
    let tile_uv = vec2(.0025,.2525) + fract(uv)*.245;
    let sample_uv = select(uv,tile_uv,bark);
    let gradient = select(1.,.245,bark);
    let stamp = textureSampleGrad(atlas,atlas_sampler,sample_uv,dpdx(uv)*gradient,dpdy(uv)*gradient).rgb;
    let leaves = textureSample(district, atlas_sampler, uv);
    let sun = normalize(vec3(0.163,0.253,-0.952));
    if mode>7.5 {
        let haze = smoothstep(38.,135.,dist);
        let edge = pow(clamp(1.-abs(dot(n,normalize(eye))),0.,1.),3.);
        let feather = tint*(vec3(.096,.083,.137)+vec3(.35,.21,.11)*edge);
        return vec4(mix(feather,vec3(.31,.19,.33),haze*.76),1.);
    }
    let rim = 1.-clamp(dot(n,normalize(eye)),0.,1.);
    let light = max(0.,dot(n,sun));
    let x = abs(p.x);
    // Pool of light under each lantern. Counter-rotate on the other bank.
    let along = abs(fract((p.z-sign(p.x)*0.54)/7.+0.5)-0.5)*7.;
    let dx = x-4.35;
    let ds = dx*dx + along*along;
    let flicker = 0.98+0.02*sin(globals.time*3.6+p.z);
    let ember = vec3(1.,0.385,0.089)*flicker;
    let glow = ember * 1.83/(0.27+ds+1.83*(p.y-1.27)*(p.y-1.27));
    let gate = abs(abs(p.z)-25.55);
    let shrine = exp(-0.33*gate-0.4*abs(x-3.2));
    let sky = vec3(0.19,0.21,0.46) * (0.77+0.45*n.y);
    let warm = vec3(1.,0.577,0.41);
    let reflected = reflect(-normalize(eye),n);
    let spec = pow(clamp(dot(reflected,sun),0.,1.),19.);
    var color = tint*stamp*(sky+glow+warm*(light*1.5+0.19+shrine*0.75));
    if mode>5.5 {
        // Thin the edge-on canopy cards before they turn into long opaque
        // streaks against the moon. Detached leaves retain their full shape.
        let facing = abs(dot(n,normalize(eye)));
        let coverage = select(smoothstep(.016,.086,facing),1.,mode>6.5 || p.y<1.);
        if leaves.a*coverage < 0.36 { discard; }
        let edge = 0.27+smoothstep(3.,9.,p.y)*0.65;
        let sunward = pow(max(0.,dot(-normalize(eye),sun)),6.);
        let petals = leaves.rgb/max(leaves.a,.36);
        color = tint*petals*(1.46+1.02*sunward+glow*0.64)*edge;
        if mode>6.5 {
            let falling = smoothstep(0.05,1.45,p.y);
            color += petals*tint*(0.28+0.86*falling);
        }
    } else if mode>4.5 {
        color = stamp*(0.7+0.91*light+shrine);
    } else if mode>3.5 {
        // Paper transmits more light head-on. Let the curved sides
        // retain a warm amber rim instead of blowing out to solid yellow.
        let transmission = 1.-0.67*rim*rim;
        color = stamp*vec3(4.47,2.78,1.83)*transmission*flicker;
    } else if mode>2.5 {
        color = stamp*vec3(1.68,0.92,0.65);
    } else if mode>1.5 {
        color += vec3(0.16,0.205,0.34)*(0.52*rim*rim+spec)*stamp;
    } else if mode>0.5 {
        color += vec3(0.86,0.51,0.19)*(0.086+0.28*rim*rim+1.56*spec);
    } else if bark {
        let tangent = normalize(vec3(n.z,0.001,-n.x));
        let normal = normalize(n + tangent*(stamp.r-.5) + cross(n,tangent)*(stamp.g-.5));
        let grazing = max(0.,dot(normal,sun));
        let bounce = max(0.,dot(normal,vec3(-sign(p.x),0.14,0.)));
        color = tint*stamp.b*(sky+warm*(0.21+1.02*grazing)+glow+ember*0.57*bounce);
    } else if p.y<0.08 && x<6. {
        // Moist polished stone. Puddles stretch the nearest lantern's reflection.
        let narrow = dx+(stamp.r-.4)*.39;
        let path = 1./(1.+narrow*narrow*13.+along*.97);
        let wet = smoothstep(.19,.74,stamp.g);
        let contact = .14+.86*smoothstep(.05,.35,ds);
        color = (color*0.49+path*ember*(0.22+wet*0.68)+vec3(.11,.13,.24)*rim*wet)*contact;
    }
    if mode<2.5 {
        let shadow = smoothstep(0.,1.6,p.y);
        let curb = smoothstep(0.,.5,abs(x-6.12));
        color *= (0.47+0.53*shadow)*(0.39+0.61*curb);
    }
    let horizon = exp(-abs(p.y-2.)*.144);
    let mist = mix(vec3(0.26,0.18,0.34),vec3(0.69,0.316,0.284),horizon);
    let fog = 1.-exp(-0.0031*dist - 0.000066*dist*dist);
    return vec4(mix(color,mist,fog),1.);
}
