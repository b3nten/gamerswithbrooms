import bevy_pbr::render::{
    forward_io::{Vertex, decompress_vertex},
    mesh_functions::get_world_from_local,
    mesh_view_bindings::view,
};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var<uniform> sun: vec4<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var lightmap: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var tiles: sampler;

struct Shadow {
    @builtin(position) position: vec4<f32>,
    @location(0) point: vec2<f32>,
    @location(1) handle: vec2<f32>,
    @location(2) world: vec2<f32>,
}

@vertex
fn vertex(input: Vertex) -> Shadow {
    let v = decompress_vertex(input, input.instance_index);
    let model = get_world_from_local(input.instance_index);
    // A small rectangle covers only the leeward side of the stone.
    let direction = -normalize(sun.xz);
    let across = vec2(direction.y,-direction.x);
    let scale = length(model[0].xyz);
    // At low sun angles the shadow of the handle extends well past
    // the shoulder. Include its rotating tip and the penumbra.
    let reach = max(.77,.181*length(sun.xz)/sun.y+.13);
    let p = (v.uv.x - 0.5) * across * 0.44 + (v.uv.y*(reach+.15)-.15) * direction;
    let world = model[3].xz + p*scale;
    var out: Shadow;
    out.position = view.clip_from_world * vec4(world.x,0.0007,world.y,1.);
    out.point = p;
    out.world = world;
    // The long axis of the enamel grip is 29 degrees off the stone's local X.
    out.handle = normalize(model[0].xz*0.87462-model[2].xz*0.48481);
    return out;
}

fn segment(p: vec2<f32>, a: vec2<f32>, b: vec2<f32>) -> f32 {
    let edge = b-a;
    return length(p-a-edge*clamp(dot(p-a,edge)/max(0.000001,dot(edge,edge)),0.,1.));
}

@fragment
fn fragment(input: Shadow) -> @location(0) vec4<f32> {
    let p = input.point;
    let slope = -sun.xz / sun.y;
    // Project the running band, rounded shoulders and rotating grip separately.
    let body = segment(p, slope*0.024, slope*0.086)-0.143;
    let shoulder = length(p-slope*0.117)-0.108;
    let grip = segment(p, slope*0.181-input.handle*0.04, slope*0.181+input.handle*0.074)-0.016;
    let stem = segment(p, slope*0.124-input.handle*0.06, slope*0.176-input.handle*0.05)-0.017;
    let blur = min(0.044,0.012 + fwidth(body)*0.6);
    let umbra = 1.-smoothstep(-blur,blur,min(body,shoulder));
    let soft = 1.-smoothstep(-0.024,0.036,min(grip,stem));
    var light = 1.;
    if sun.w == -5. {
        light = textureSampleLevel(lightmap,tiles,clamp(input.world/vec2(7.,48.)+0.5,vec2(0.003),vec2(0.997)),0.).r;
    } else if sun.w == -2. {
        light = textureSampleLevel(lightmap,tiles,input.world/vec2(32.,64.)+0.5,0.).r;
    } else if sun.w == 1. {
        light = textureSampleLevel(lightmap,tiles,input.world/vec2(12.,56.)+0.5,0.).r;
    }
    let opacity = (0.068+0.40*light)*max(umbra,soft*0.79);
    return vec4(0.009,0.023,0.054,opacity);
}
