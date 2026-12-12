import bevy_pbr::render::{
    forward_io::{Vertex, decompress_vertex},
    mesh_functions::get_world_from_local,
    mesh_view_bindings::{view, globals},
};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var basalt: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var tiles: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var geology: texture_2d<f32>;

struct Caldera {
    @builtin(position) position: vec4<f32>,
    @location(0) world: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) color: vec4<f32>,
}

@vertex
fn vertex(input: Vertex) -> Caldera {
    let v = decompress_vertex(input, input.instance_index);
    var p = v.position;
    var out: Caldera;
    out.color = v.color;
    if abs(v.color.a*16.-5.) < .5 {
        let seed = v.color.rgb;
        let age = fract(seed.x + globals.time*(.14+.13*seed.y));
        let phase = 6.283*(seed.z+age);
        p.x += age*(2.7*seed.y-.82)+.25*sin(phase*1.8);
        p.z += age*3.7+sin(phase)*.48;
        p.y += age*(3.+12.*seed.z)*(1.45-age*.56);
        let across = normalize(vec2(view.world_position.z-p.z,p.x-view.world_position.x));
        let extent = .012+.017*seed.y;
        let moved = p.xz + across*v.uv.x*extent; p = vec3(moved.x,p.y,moved.y);
        p.y += v.uv.y*extent*1.7;
        out.color.x = (1.-smoothstep(.36,1.,age))*(.68+.28*sin(27.*phase));
    }
    let world = get_world_from_local(input.instance_index)*vec4(p,1.);
    out.world = world.xyz;
    out.position = view.clip_from_world * world;
    out.uv = v.uv;
    out.normal = v.normal;
    return out;
}

fn magma(energy: f32) -> vec3<f32> {
    let hot = max(0.,energy);
    let amber = hot*hot*hot;
    return vec3(3.9*hot*hot, .68*amber*hot, .041*amber*amber);
}

@fragment
fn fragment(input: Caldera) -> @location(0) vec4<f32> {
    let p = input.world;
    let n = normalize(input.normal);
    let mode = input.color.a*16.;
    let delta = view.world_position-p;
    let eye = normalize(delta);
    let dist = length(delta);
    let sun = normalize(vec3(.05,.225,-1.));
    let time = globals.time;
    let footprint = max(length(dpdx(p)),length(dpdy(p)));
    let lod = clamp(log2(max(1.,footprint*155.)),0.,6.);
    let facing = max(0.,dot(-eye,sun));
    var col = vec3(0.);
    if abs(mode-5.) < .5 {
        if dot(input.uv,input.uv) > .76*input.color.r { discard; }
        return vec4(vec3(7.4,1.61,.18)*input.color.r,1.);
    }
    if mode>5.5 {
        let uv = input.uv;
        let flow = vec2(uv.x*.75,uv.y*1.31-.086*time);
        let plate = textureSampleLevel(geology,tiles,flow,lod).rgb;
        let current = textureSampleLevel(geology,tiles,flow*vec2(1.7,.51)-vec2(0.,time*.08),lod).b;
        let finger = .5+.5*cos(65.*uv.x+2.*sin(uv.y*14.)+plate.r*2.);
        let intensity = .26+.49*plate.b+.44*current+.14*finger;
        let edge = smoothstep(.36,.51,abs(uv.x-.5)+plate.r*.04);
        col = mix(magma(intensity),vec3(.072,.03,.039),edge);
    } else if mode>1.5 && mode<2.5 {
        // Floating clinker cools from the centre. A slower second flow
        // continually opens and closes seams in the crust.
        let flow = vec2(.008*time, .018*time);
        let rock = textureSampleLevel(geology,tiles,p.xz*.086+flow,lod).rgb;
        let heat = textureSampleLevel(geology,tiles,p.zx*.174-flow*.46+rock.rg*.05,lod).b;
        let crust = textureSampleLevel(basalt,tiles,p.xz*.23+flow,lod).rgb;
        let seam = rock.b*(.64+.34*heat)+.29*heat+.071*sin(p.x*.91+time);
        // Cooled clinker floats above a much hotter, intermittent channel.
        let film = smoothstep(.045,.38,seam+.27*crust.b);
        col = crust*vec3(.22,.16,.22) + magma(.085+seam)+vec3(.042,.018,.024)+vec3(.36,.043,.003)*film;
    } else {
        // Project along the dominant face, and rotate tangent-space relief
        // back into the same frame. Keep the ash bands level on the cliffs.
        let cap = abs(n.y)>.72;
        let u = select(vec3(1.,0.,0.),vec3(0.,0.,1.),!cap && abs(n.x)>abs(n.z));
        let v = select(vec3(0.,1.,0.),vec3(0.,0.,1.),cap);
        let uv = vec2(dot(p,u),dot(p,v))*.219;
        let rock = textureSampleLevel(basalt,tiles,uv,lod).rgb;
        let fine = textureSampleLevel(geology,tiles,uv,lod).rgb;
        let field = textureSampleLevel(basalt,tiles,p.xz*.027+p.y*.021,lod*.55).r;
        let slope = u*(fine.x-.5)+v*(fine.y-.5);
        let micro = normalize(n+1.37*(slope-dot(slope,n)*n));
        let sun_access = select(1.,.07+.93*input.uv.x,mode<.5);
        let key = max(0.,dot(micro,sun))*sun_access;
        let rim = pow(1.-clamp(dot(micro,eye),0.,1.),4.);
        let sky = vec3(.19,.32,.62)*(.72+.44*micro.y);
        let frost = smoothstep(.79,.98,micro.y+.42*(field-.25))*(1.-smoothstep(3.,8.,p.y));
        let tone = input.color.rgb;
        let rock_color = mix(rock*tone.r*(.41+field*1.27),vec3(.24,.43,.66)*(.58+rock.b),frost);
        let horizon = vec3(2.82,1.03,.45)*key;
        let bounce = (.25+tone.b)*exp(-.86*max(0.,p.y+.38))*(.8+.17*sin(1.36*time+p.z));
        let glint = pow(max(0.,dot(reflect(-eye,micro),sun)),28.)*sun_access;
        let ao = select(1.,.38+.62*smoothstep(.0,.76,input.uv.y),mode<.5);
        col = rock_color*(sky+horizon)*tone.g*ao + .075*rim*vec3(.54,.52,.83);
        col += vec3(1.,.29,.075)*(.49*glint+.05*rim*key);
        col += vec3(.92,.136,.021)*bounce*(rock.r+.06)*max(.09,.72-micro.y);
        if mode<.5 {
            let joint = fract(p.y*.77+field*.68+fine.x*.071+p.x*.15+p.z*.08);
            col *= .63+.37*smoothstep(.006,.072,abs(joint-.5));
            let vent = vec3(abs(p.x)-9.,max(0.,p.y-3.),p.z+select(17.,29.,p.x>0.));
            let lava_light = 1./(1.+.09*dot(vent,vent));
            let crust = smoothstep(.56,.96,tone.b) * (1.-smoothstep(.13,4.6,p.y));
            col += magma(fine.b*crust*.99)+vec3(1.,.19,.024)*(.094+rock.r)*lava_light;
            col += vec3(.29,.048,.009)*exp(-abs(p.y)*2.31)*tone.b;
        }
        if mode>2.5 && mode<3.5 {
            // A few long, branching rivers follow the cone from the rim.
            let q = input.uv;
            let river = q.x*9.+.14*sin(q.y*15.+q.x*57.)+.09*sin(q.y*29.);
            let branch = abs(fract(river)-.5);
            let width = .009+.044*q.y+.069*field;
            let stream = smoothstep(.11,.74,q.y)*(1.-smoothstep(.0,width,branch));
            let melt = textureSampleLevel(geology,tiles,q*vec2(14.,4.)+vec2(0.,time*.043),lod).b;
            let scatter = smoothstep(.24,.8,melt);
            let shoulder = 1.-smoothstep(.005,.18,branch);
            col += magma((.71+.53*melt)*stream+.78*smoothstep(.93,1.,q.y)+.43*scatter*shoulder);
        }
        if mode>3.5 { col = vec3(.037,.20,.29)+rock*.24; }
    }
    let haze = vec3(.084,.064,.134)+vec3(.62,.214,.061)*pow(facing,7.);
    let fog = 1.-exp(-.0078*dist);
    return vec4(mix(col,haze,fog),1.);
}
