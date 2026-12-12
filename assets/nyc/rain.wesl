import bevy_pbr::render::{
    forward_io::{Vertex, decompress_vertex},
    mesh_view_bindings::{view, globals},
};

struct Drop {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
    @location(1) light: vec3<f32>,
}

@vertex
fn vertex(input: Vertex) -> Drop {
    let particle = decompress_vertex(input, input.instance_index);
    let seed = particle.position;
    let t = globals.time;
    let speed = 7.35 + 1.55*sin(seed.z*3. + seed.x);
    let elapsed = (12.-seed.y + t*speed)/12.;
    let age = fract(elapsed);
    // A fresh starting position for each fall, coherent across all four
    // corners. Wind shear increases above street level.
    let cycle = floor(elapsed);
    let jitter = fract(vec2(.6147,.3281)*cycle + seed.y*.731) - .5;
    let gust = 1.17 + .44*sin(.83*t + seed.z*.075);
    let drift = vec2(gust,.28)*age*(1.8-.55*age);
    let xz = seed.xz + 2.35*jitter + drift;
    let y = 12.*(1.-age);
    let center = vec3(xz.x,y,xz.y);
    let distance = length(center-view.world_position);
    let visible = smoothstep(1.8,4.2,distance)*(1.-smoothstep(20.,36.,distance));
    let fade = visible*smoothstep(.02,.16,y)*(1.-smoothstep(10.,12.,y));
    let width = .0035+.00069*distance;
    let extent = particle.uv*2.-1.;
    let slope = vec3(-gust*(1.8-1.1*age)/12.,1.,-.027);
    let streak = slope*(speed*.0105+.001*distance);
    let delta = extent.x*view.world_from_view[0].xyz*width+extent.y*streak;
    // Pool warm highlights under the lamps and cool ones above the curbs.
    let dz = abs(fract((xz.y-1.)/20.)-.5)*20.;
    let dx = abs(xz.x)-10.7;
    let lamp = (1.-smoothstep(4.,4.65,y))/(1.+(dx*dx+dz*dz)*.51);
    let curb = smoothstep(1.35,4.7,abs(xz.x));
    let light = mix(vec3(.056,.087,.125),vec3(.13,.21,.32),curb)+lamp*vec3(.94,.58,.26);
    var out: Drop;
    out.position = view.clip_from_world*vec4(center+delta,1.);
    out.uv = extent;
    out.light = light*fade*select(.53,0.,view.clip_from_view[3][3]==1.);
    return out;
}

@fragment
fn fragment(input: Drop) -> @location(0) vec4<f32> {
    let core = 1.-smoothstep(.03,1.,abs(input.uv.x));
    let taper = (1.-input.uv.y*input.uv.y)*(.82-.18*input.uv.y);
    return vec4(input.light*core*taper,0.);
}
