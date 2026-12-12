import bevy_pbr::render::{
    forward_io::{Vertex, decompress_vertex},
    mesh_functions::get_world_from_local,
    mesh_view_bindings::{view, globals},
};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var peaks: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var linear_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var details: texture_2d<f32>;

struct Valley {
    @builtin(position) position: vec4<f32>,
    @location(0) world: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) color: vec4<f32>,
}

@vertex
fn vertex(input: Vertex) -> Valley {
    let v = decompress_vertex(input, input.instance_index);
    var p = v.position;
    var normal = v.normal;
    let mode = v.color.a * 16.;
    if mode > 4.5 && mode < 7.5 {
        // The entire train returns behind the valley walls in one step.
        p.x += 232.*(fract(0.47+globals.time / 40.)-0.5);
    } else if mode > 9.5 && mode < 10.5 {
        // One minute between round trips. The moving grip follows the
        // tangent of the same parabola sampled in tools/alps.py.
        let phase = globals.time*0.104719755 - 0.73;
        let run = 20.*sin(phase);
        let pivot = 18.54;
        if mode > 10.12 {
            p.y += p.x*(0.14+0.0054*run);
        } else {
            // Cabin swings about the grip under acceleration and wind.
            let angle = -0.022*sin(phase)+0.016*sin(phase*17.);
            let swing = mat2x2<f32>(vec2(cos(angle),sin(angle)),vec2(-sin(angle),cos(angle)));
            let hinge = vec2(0.,pivot);
            p = vec3(hinge+swing*(p.xy-hinge),p.z);
            normal = vec3(swing*normal.xy,normal.z);
        }
        p.x += run;
        p.y += 0.14*run + 0.0027*run*run;
    } else if mode > 3.5 && mode < 4.5 {
        let offset = (fract(v.uv.x*4.)-0.5) * v.color.r * 12.24;
        p.x -= offset;
        let dir = normalize(view.world_position.xz-p.xz);
        p.x += dir.y*offset;
        p.z -= dir.x*offset;
    }
    let world = get_world_from_local(input.instance_index)*vec4(p,1.);
    var out: Valley;
    out.world = world.xyz;
    out.position = view.clip_from_world * world;
    out.uv = v.uv;
    out.normal = normal;
    out.color = v.color;
    return out;
}

// Approximate the opposing ridgeline in the glazing without a second
// reflection camera. World-space rays keep highlights stable in motion.
fn glazing(r: vec3<f32>, facing: f32, tint: vec3<f32>) -> vec3<f32> {
    let a = r.x + 0.7*r.z;
    let ridge = .23+.135*sin(9.*a)+.044*sin(37.*a)+.012*sin(108.*a);
    let sky = smoothstep(ridge-.035,ridge+.035,r.y);
    let frost = smoothstep(ridge-.19,ridge-.025,r.y);
    let reflected = mix(vec3(.036,.068,.105)+vec3(.32,.41,.58)*frost,vec3(.55,.76,.99),sky);
    let fresnel = .12+.58*pow(1.-clamp(facing,0.,1.),4.);
    return tint*(.31+.09*sin(a*28.))+reflected*fresnel;
}

@fragment
fn fragment(input: Valley) -> @location(0) vec4<f32> {
    let p = input.world;
    let n = normalize(input.normal);
    let delta = view.world_position-p;
    let dist = length(delta);
    let view_dir = normalize(delta);
    let mode = input.color.a * 16.;
    let sun = normalize(vec3(-0.42,0.53,-1.));
    let toward = max(0.,dot(-view_dir,sun));
    let key = max(0., dot(n,sun));
    let light = vec3(0.14,0.265,0.51)*(0.7+0.3*n.y) + vec3(1.85,1.23,0.64)*key;
    let tint = input.color.rgb*input.color.rgb;
    var col = tint*light;
    let lobe = pow(toward,18.);
    var mist = vec3(0.44,0.64,0.92)+vec3(1.,0.62,0.29)*lobe;
    let side = select(p.x,p.z,abs(n.x)>abs(n.z));
    let lod = clamp(log2(max(1.,dist*.174)),0.,4.);
    if mode>0.5 && mode<1.5 {
        col = textureSampleLevel(peaks,linear_sampler,input.uv,0.).rgb*1.93;
        // Reproject the ridged limestone across the steep faces as fine
        // strata. Top-down atlas texels otherwise stretch on vertical cliffs.
        let cliff = vec2(p.x+.6*p.z-p.y*.22,p.y+.08*p.x+.16*p.z);
        let grain_uv = vec2(.32,.22)+abs(fract(cliff*vec2(.018,.012))*2.-1.)*vec2(.24,.17);
        let detail = textureSampleLevel(peaks,linear_sampler,grain_uv,0.).b;
        let relief = clamp((detail-.13)*1.5,-.19,.35);
        col *= 1.+relief;
        let depth = .00041*dist + .35*exp(-max(0.,p.y)*.072);
        return vec4(mix(col,mist,depth),1.);
    } else if mode>1.5 && mode<2.5 {
        // Reflect alternate snow tiles so the noise is continuous at each edge.
        let wind = vec2(dot(p.xz,vec2(0.8,0.6)),dot(p.xz,vec2(-0.6,0.8)));
        let uv = vec2(0.502)+abs(fract(wind*0.1425)*2.-1.)*0.496;
        let surface = textureSampleLevel(details,linear_sampler,uv,lod);
        let snow = surface.r;
        let ripple = (sqrt(surface.g)-.46)*.93;
        let slope = max(0.,dot(n,sun)+ripple);
        let diffuse = tint*(vec3(.117,.243,.51)*(.7+.3*n.y)+vec3(1.66,1.12,.67)*slope);
        var shade = input.uv.x;
        if abs(p.x)<12. && abs(p.z)<31. {
            let shadow_uv = p.xz/vec2(64.,128.)+.75;
            shade *= textureSampleLevel(details,linear_sampler,shadow_uv,0.).b;
        }
        // Project the snow caps and wood rails of each seven-metre bay.
        // The two gaps on the east bank face the chalet doors.
        if abs(p.x)>4.5 && abs(p.x)<8.5 {
            let dx = p.x-sign(p.x)*6.42;
            let along = p.z-dx/0.42;
            let missing = p.x>0. && along > -14. && along < 0.;
            if !missing && abs(along)<21. {
                let local = abs(fract(along/7.)-0.5)*7.;
                let post = min(local,abs(local-2.36));
                let rail = min(abs(dx-0.51),abs(dx-0.98));
                let contact = 1.-smoothstep(0.,0.37,length(vec2(dx,post)));
                let bar = (1.-smoothstep(0.025,0.17,rail))*(1.-smoothstep(2.3,2.76,local));
                let upright = (1.-smoothstep(0.025,0.3,post))*smoothstep(-0.12,0.08,dx)*(1.-smoothstep(1.07,1.29,dx));
                shade *= 1.-max(contact*0.76,max(bar,upright)*0.58);
            }
        }
        let bank = max(abs(p.x)-2.8,abs(p.z)-23.2);
        let rim = 1.-smoothstep(-0.2,0.52,bank+snow*0.29);
        let sparkle = pow(max(0.,snow-.45),3.)*3.9;
        let glint = pow(max(0.,dot(n,normalize(view_dir+sun))),19.)*.049;
        col = (diffuse*(.8+.47*snow) + sparkle + glint) * mix(vec3(.09,.18,.34),vec3(1.),shade);
        col = mix(col,vec3(0.08,0.32,0.45),rim*0.63);
    } else if mode>2.5 && mode<3.5 {
        let uv = vec2(0.502,0.002)+fract(vec2(side,-p.y)/4.)*0.496;
        let stone = textureSampleLevel(details,linear_sampler,uv,lod).rgb;
        let stain = 0.83+0.08*cos(side*1.78)+0.09*cos(side*5.88);
        col = stone*light*stain*tint*1.9;
    } else if mode>3.5 && mode<4.5 {
        let pine = textureSampleLevel(details,linear_sampler,input.uv,clamp(log2(max(1.,dist*.017)),0.,3.)).rgb;
        if pine.b<0.018 { discard; }
        col = pine*(vec3(0.23,0.39,0.68)+vec3(0.9,0.6,0.36)*smoothstep(0.,0.76,fract(input.uv.x*4.)));
    } else if mode>4.5 && mode<7.5 {
        if abs(p.x)>53. { discard; }
        let sheen = pow(1.-clamp(dot(view_dir,n),0.,1.),4.);
        col = tint*(vec3(.59,.55,.71)*(.92+.42*n.y)+key*1.32)+.074*sheen;
        if mode>5.5 && mode<6.5 {
            let r = reflect(-view_dir,n);
            col = glazing(r,dot(view_dir,n),tint);
        }
    } else if mode>7.5 && mode<8.5 {
        let grain = textureSampleLevel(details,linear_sampler,vec2(0.002,0.502)+fract(vec2(side,-p.y)*0.25)*0.496,lod).r;
        col = tint*(light+vec3(0.24,0.118,0.037))*(grain*1.34+0.12);
    } else if mode>8.5 && mode<9.5 {
        let uv = input.uv;
        let a = abs(uv.x-.5);
        let curtain = smoothstep(.25,.4,a+uv.y*.11);
        let folds = .47+.28*cos(uv.x*79.);
        let lamp = exp(-11.*dot(uv-vec2(.46,.36),uv-vec2(.46,.36)));
        let interior = (lamp*2.7+.44+.5*(1.-uv.y))*mix(1.,folds,curtain);
        col = tint*interior+vec3(.027,.04,.055)*uv.y;
    } else if mode>9.5 && mode<10.5 {
        let sheen = pow(1.-clamp(dot(view_dir,n),0.,1.),4.);
        col = tint*(vec3(.69,.64,.8)*(.88+.51*n.y)+vec3(1.26,.94,.78)*key)+.095*sheen;
        if tint.b>0.5 && tint.r<0.4 {
            let r = reflect(-view_dir,n);
            col = glazing(r,dot(view_dir,n),tint);
            col += vec3(.28,.32,.39)*pow(max(0.,dot(r,sun)),12.);
        }
    } else if mode>10.5 {
        let uv = vec2(.502)+fract(p.xz*.83+p.y*.51)*.496;
        let grain = textureSampleLevel(details,linear_sampler,uv,lod);
        let rough = grain.r;
        let cover = smoothstep(.54,.71,n.y+.34*(rough-.36));
        let chipped = normalize(n+vec3(sqrt(grain.rg)-vec2(.60,.46),0.)*.78);
        let sunlight = max(.0,dot(chipped,sun));
        let mineral = tint*(.25+1.56*rough)*(vec3(.161,.263,.46)+vec3(1.7,1.21,.69)*sunlight);
        col = mix(mineral,vec3(.94,.97,1.)*light,cover);
    }
    if mode>6.5 && mode<7.5 {
        col = tint*2.4;
    }
    let fog = 1.-exp(-0.0017*dist);
    return vec4(mix(col,mist,fog),1.);
}
