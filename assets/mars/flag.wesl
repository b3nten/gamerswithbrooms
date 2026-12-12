import bevy_pbr::render::{
    forward_io::{Vertex, decompress_vertex},
    mesh_functions::get_world_from_local,
    mesh_view_bindings::{view, globals},
};

struct Cloth {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
    @location(1) normal: vec3<f32>,
}

@vertex
fn vertex(input: Vertex) -> Cloth {
    let local = decompress_vertex(input, input.instance_index);
    let model = get_world_from_local(input.instance_index);
    let u = local.uv.x;
    let v = local.uv.y;
    // Phase travels from the hoist towards the fly. Gusts propagate across
    // the two poles, with a smaller ripple along the loose lower hem.
    let t = globals.time - model[3].z * 0.076;
    let gust = 0.77 + 0.23 * sin(t * 1.17 - 2. * u);
    let wave = 8.5 * u - 4.2 * t + 0.73 * v + 0.48 * sin(2.8 * u - t);
    let ripple = 17. * u + 2.4 * v - 7.6 * t;
    let billow = gust * (0.26 * sin(wave) + 0.066 * sin(ripple));
    let sag = 0.095 * sin(3.141593 * u) + 0.085 * u * (1. - gust);
    let lift = (0.078 * sin(wave + 0.95) + v * 0.035 * sin(ripple)) * gust;
    let fold = vec3(-u * (0.09 + 0.074 * gust), u * lift - sag, u * billow);
    let world = model * vec4(local.position + fold, 1.);
    // Differentiate the travelling waves in cloth coordinates. Interpolating
    // these normals lets highlights roll across the coarse grid continuously.
    let dg = vec2(-0.46 * cos(t * 1.17 - 2. * u), 0.);
    let dw = vec2(8.5 + 1.344 * cos(2.8 * u - t), 0.73);
    let dr = vec2(17., 2.4);
    let du = vec2(1., 0.);
    let dv = vec2(0., 1.);
    let dx = (2.72 - 0.09 - 0.074 * gust) * du - u * 0.074 * dg;
    let ds = (0.095 * 3.141593 * cos(3.141593 * u) + 0.085 * (1. - gust)) * du - 0.085 * u * dg;
    let dl = dg * (lift / gust) + gust * (0.078 * cos(wave + 0.95) * dw
        + 0.035 * (dv * sin(ripple) + v * cos(ripple) * dr));
    let dy = -1.43 * dv + du * lift + u * dl - ds;
    let db = dg * (billow / gust) + gust * (0.26 * cos(wave) * dw + 0.066 * cos(ripple) * dr);
    let dz = du * billow + u * db;
    let n = cross(vec3(dx.x,dy.x,dz.x), vec3(dx.y,dy.y,dz.y));
    var out: Cloth;
    out.position = view.clip_from_world * world;
    out.normal = normalize((model * vec4(n, 0.)).xyz);
    out.uv = local.uv;
    return out;
}

@fragment
fn fragment(input: Cloth) -> @location(0) vec4<f32> {
    let uv = input.uv;
    let white = vec3(0.92,0.87,0.79);
    let stripe = 0.5 - abs(fract(uv.y * 6.5 + 0.25) - 0.5);
    let fringe = min(0.24, fwidth(uv.y) * 3.);
    let red = smoothstep(0.25-fringe, 0.25+fringe, stripe);
    var colour = mix(white, vec3(0.74,0.013,0.029), red);
    // Nine staggered rows of five-pointed stars on the canton.
    let grid = uv * vec2(17.5, 130./7.);
    let row = floor(grid.y + 0.5);
    let off = 0.5 * (1. - (row - 2. * floor(row*0.5)));
    let col = floor(grid.x - off + 0.5);
    let cell = (grid - vec2(col + off,row)) * vec2(1.9,1.);
    let angle = atan2(cell.x, -cell.y);
    let radius = 0.31 + 0.12 * cos(5.*angle);
    let feather = min(0.35,0.45 * fwidth(grid.y));
    let star = 1. - smoothstep(radius-feather,radius+feather,length(cell));
    if uv.x < 0.4 && uv.y < 7./13. {
        let inside = row >= 1. && row <= 9. && col >= 1. && col + off <= 6.;
        colour = mix(vec3(0.012,0.029,0.145),white,select(0.,star,inside));
    }
    // Folded canvas binding at the pole and a double layer at the hem.
    let aa = max(fwidth(uv), vec2(0.0001));
    let binding = 1. - smoothstep(0.021-aa.x, 0.021+aa.x, uv.x);
    colour = mix(colour, vec3(0.68,0.61,0.49), binding);
    let hem = min((1. - uv.x) * 1.9, min(uv.y, 1. - uv.y));
    let footprint = max(aa.x * 1.9, aa.y);
    let band = 1. - smoothstep(0.024-footprint, 0.024+footprint, hem);
    colour *= 1. - 0.22 * band * (1. - smoothstep(0.018,0.06,footprint));
    let normal = normalize(input.normal);
    let sun = normalize(vec3(-0.79,0.35,-1.));
    let key = abs(dot(normal,sun));
    let light = vec3(0.29,0.31,0.46) + vec3(1.13,0.75,0.46)*key;
    return vec4(colour * light,1.);
}
