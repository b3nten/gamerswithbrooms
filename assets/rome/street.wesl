import bevy_pbr::render::{
    forward_io::{Vertex, decompress_vertex},
    mesh_functions::get_world_from_local,
    mesh_view_bindings::{view, globals},
};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var rock: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var linear_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var details: texture_2d<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(3) var<uniform> reaction: vec4<f32>;

struct Arena {
    @builtin(position) position: vec4<f32>,
    @location(0) world: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) color: vec4<f32>,
}

@vertex
fn vertex(input: Vertex) -> Arena {
    let v = decompress_vertex(input, input.instance_index);
    var p = v.position;
    var normal = v.normal;
    let mode = v.color.a * 16.;
    if mode > 3.5 && mode < 4.5 {
        let axis = normalize(v.color.rg * 2. - 1.);
        let along = vec2(axis.y,-axis.x);
        let u = v.uv.x;
        let h = v.uv.y;
        let clock = globals.time - dot(p.xz,vec2(.084,.045));
        if v.color.b < .5 {
            // Roof standards attach along their full left edge. The wind
            // travels out to the free corner with a smaller flutter at the hem.
            let phase = 8.1*u - 3.8*clock + h*.82;
            let ripple = 15.*u - 6.2*clock + h*2.6;
            let roll = .31*sin(phase)+.076*sin(ripple);
            let shift = (axis*roll - along*.16)*u;
            p += vec3(shift.x,u*(.19+.16*sin(phase+.74)+.08*h*cos(ripple)),shift.y);
            let slope = (roll+u*(2.511*cos(phase)+1.14*cos(ripple)))/3.74;
            let facing = axis-along*slope;
            normal = normalize(vec3(facing.x,u*(.254*cos(phase)+.198*cos(ripple))/2.38,facing.y));
        } else {
            // The hanging banners move about the crossbar in each arch.
            let wind = 2.7*clock + 6.28*u - h*4.4;
            let shift = along*(h*h*.115*cos(wind))+axis*h*(.15*sin(wind)+.167);
            p += vec3(shift.x,h*h*.046*sin(wind),shift.y);
        }
    } else if mode > 4.5 && mode < 5.5 {
        // The upper body moves above a fixed seat. The release travels
        // along both stands, then the far end leads the reaction at the hog.
        let seed = v.color.rgb;
        let torso = smoothstep(.05,.9,fract(1.-v.uv.y*16.));
        let clock = globals.time - reaction.x;
        let age = select(clock,clock+reaction.z,clock<0.);
        let distance_to_end = select(51.-p.z,51.+p.z,reaction.y>.9);
        let delay = .013*distance_to_end + .34*seed.x;
        let t = age-delay;
        let rise = smoothstep(0.,.34,t)*(1.-smoothstep(1.+seed.z*.55,2.3,t));
        let phase = seed.y*6.283 + globals.time*(1.3+seed.z*1.2);
        let cheer = reaction.y*rise*smoothstep(.06,.41,seed.y);
        let bounce = .067*sin(6.8*t+seed.x*5.);
        p.y += torso*(.043*sin(phase)+cheer*(.46+.21*seed.z+bounce));
        let lean = .035*cos(phase)+cheer*.068*sin(phase*2.);
        p += vec3(v.normal.z,0.,-v.normal.x)*torso*lean;
    }
    let world = get_world_from_local(input.instance_index)*vec4(p,1.);
    var out: Arena;
    out.world = world.xyz;
    out.position = view.clip_from_world * world;
    out.uv = v.uv;
    out.normal = normal;
    out.color = v.color;
    return out;
}

@fragment
fn fragment(input: Arena) -> @location(0) vec4<f32> {
    let p = input.world;
    var n = normalize(input.normal);
    let delta = view.world_position-p;
    let dist = length(delta);
    let view_dir = normalize(delta);
    let mode = input.color.a * 16.;
    let sun = normalize(vec3(-.33,.49,-1.));
    let toward = max(0.,dot(-view_dir,sun));
    let warm = vec3(3.48,1.93,.8);
    var tint = input.color.rgb*input.color.rgb;
    let side = select(p.x,p.z,abs(n.x)>abs(n.z));
    let horizontal = abs(n.y)>.65;
    let plane = select(vec2(side,-p.y),p.xz,horizontal);
    let lod = clamp(log2(max(1.,dist*.154)),0.,5.);
    let ground_uv = clamp((p.xz+p.y*vec2(.33,1.)/.49)/vec2(128.,208.)+.25,vec2(.001),vec2(.499));
    // Court and gallery-only sunlight share a fetch with sand wear. The
    // gallery mask keeps the marble out of its own projected silhouette.
    let court = textureSampleLevel(details,linear_sampler,ground_uv,0.).rgb;
    let shadow = select(court.r,court.g,mode>5.5 && mode<7.5);
    var direct = mix(shadow,smoothstep(-18.,23.,p.z)*.85+.15,smoothstep(1.,12.,p.y));
    var ambient = vec3(.29,.229,.236)*(1.+.44*n.y);
    let radius = length(p.xz/vec2(31.,51.));
    if mode<2.5 || mode>8.5 {
        let sand = mode>1.5 && mode<2.5;
        let uv = vec2(0.,select(0.,.5,sand))+fract(plane*select(.235,.316,sand))*vec2(.998,.498)+.001;
        let packed = textureSampleLevel(rock,linear_sampler,uv,lod).rgb;
        let relief = sqrt(packed.rg)-vec2(.473);
        let normal_map = select(vec3(relief.x,-relief.y,0.),vec3(0.,-relief.y,relief.x),abs(n.x)>abs(n.z));
        n = normalize(n+select(normal_map,vec3(relief.x,0.,relief.y),horizontal)*.91);
        if mode<.5 || sand {
            tint *= packed.b*1.33;
        } else {
            tint *= .77+.41*packed.b;
        }
        if sand {
            let track = abs(p.x)-4.18;
            let edge = max(track,abs(p.z)-24.4);
            let deposit = .88+.067*sin(p.x*1.57+p.z*.42)+.037*cos(p.z*5.9+packed.b*4.);
            tint *= deposit*smoothstep(-.18,.24,edge)*(.12+1.42*court.b);
            let near_wall = length(p.xz/vec2(16.,32.));
            tint *= .39+.61*smoothstep(.0,.103,.996-near_wall);
            let marker = min(length(vec2(abs(p.x)-7.34,abs(p.z)-22.5)),length(vec2(abs(p.x)-11.5,p.z+5.)));
            tint *= .39+.61*smoothstep(1.3,2.55,marker);
        } else if mode>8.5 {
            // Tesserae form a continuous red and charcoal Greek key border.
            let q = select(p.xz,p.zx,abs(p.z)>24.);
            let a = abs(q.x)-select(3.91,24.19,abs(p.z)>24.);
            let b = fract(q.y*1.83);
            let x = floor(b*7.);
            let y = floor((a+.266)*13.15);
            let key = (x==0. && y<6.) || (x<=5. && y==1.) || (x==5. && y>=1. && y<=5.) ||
                (x>=2. && x<=5. && y==5.) || (x==2. && y>=3. && y<=5.) || (x==3. && y==3.);
            tint *= select(vec3(1.),vec3(.126,.043,.028),key);
            tint *= .64+.36*smoothstep(.032,.17,min(fract(p.x*26.),fract(p.z*26.)));
        } else {
            // Occlusion from the cornice softens glints at the foot of the cavea.
            let podium = length(p.xz/vec2(16.,32.));
            direct *= 1.-.58*smoothstep(.85,.96,podium)*(1.-smoothstep(3.8,4.8,p.y));
            let stain = .93+.07*cos(side*2.34)+.054*cos(side*7.83);
            let bevel = smoothstep(-.22,.45,dot(n,sun));
            tint *= (.79+.28*bevel);
            tint *= stain*(.71+.29*smoothstep(0.,1.34,p.y));
        }
    } else if mode<3.5 {
        let relief_uv = vec2(.501,.501)+fract(plane*vec2(.146,.28))*vec2(.498,.498);
        tint = textureSampleLevel(details,linear_sampler,relief_uv,lod*.55).rgb;
    } else if mode<4.5 {
        let uv = vec2(.501,.001)+input.uv*vec2(.248,.498);
        let silk = textureSampleLevel(details,linear_sampler,uv,lod*.67).rgb;
        let phase = input.uv.x*18.84+.76*sin(input.uv.y*4.5+globals.time*2.7)+input.uv.y*1.33;
        tint = silk*(1.21+.58*sin(phase)+.18*cos(phase*3.));
        ambient += vec3(.59,.31,.14);
    } else if mode<5.5 {
        let crowd = textureSampleLevel(details,linear_sampler,input.uv,lod*.28).rgb;
        if crowd.r+crowd.g+crowd.b<.015 { discard; }
        tint = crowd*(.39+.75*smoothstep(.12,.93,fract(1.-input.uv.y*16.)));
        // Backlight catches the upper edges of robes and raised arms.
        let height = fract(1.-input.uv.y*16.);
        let backlight = smoothstep(.54,.89,height)*smoothstep(-.1,.83,-dot(n,sun));
        ambient += vec3(.07,.037,.016)+vec3(.69,.31,.084)*backlight;
        direct = smoothstep(-32.,24.,p.z);
    } else if mode<6.5 {
        let rim = pow(1.-max(.0,dot(n,view_dir)),3.);
        let grain_uv = fract(vec2(side,-p.y)*.39)*vec2(.998,.498)+vec2(.001,.501);
        let grain = textureSampleLevel(rock,linear_sampler,grain_uv,lod).b;
        let occlusion = smoothstep(.26,.97,input.uv.x);
        let soft = max(.0,dot(n,normalize(vec3(-.83,.42,.21))));
        ambient = vec3(.108,.096,.119)+soft*vec3(.48,.36,.219)+rim*vec3(.84,.47,.185);
        tint *= (.68+.66*grain)*(.48+.58*occlusion);
    } else if mode<7.5 {
        ambient += vec3(.3,.16,.08)+5.*pow(max(0.,dot(reflect(-view_dir,n),sun)),15.);
    } else {
        tint = vec3(.059,.035,.025);
    }
    if radius>.97 {
        tint *= .53+.47*smoothstep(.98,1.012,2.-radius);
    }
    if mode<3.5 || mode>6.5 {
        let under = abs(fract((p.y-2.4)/8.6)-.99);
        tint *= .79+.21*smoothstep(.0,.093,under);
    }
    let key = max(0.,dot(n,sun));
    let lobe = pow(toward,13.);
    let mist = vec3(.72,.51,.42)+vec3(1.03,.56,.21)*lobe;
    let fog = 1.-exp(-.0025*dist);
    var col = tint*(ambient+warm*direct*key);
    let middle = mix(p,view.world_position,.31);
    let ray_uv = clamp((middle.xz+middle.y*vec2(.33,1.)/.49)/vec2(128.,208.)+.25,vec2(.001),vec2(.499));
    let shaft = textureSampleLevel(details,linear_sampler,ray_uv,1.).r;
    col += warm*shaft*fog*lobe*.34;
    return vec4(mix(col,mist,fog),1.);
}
