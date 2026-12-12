import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var atlas: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var atlas_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var district: texture_2d<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(3) var<uniform> angles: vec4<f32>;

// Bevelled spears with short counterweights. The second component gives
// the signed distance to the inset luminous strip.
fn hand(dial: vec2<f32>, angle: f32, reach: f32, width: f32) -> vec2<f32> {
    let axis = vec2(sin(angle),-cos(angle));
    let u = dot(dial,axis);
    let x = abs(dot(dial,vec2(axis.y,-axis.x)));
    let edge = x-width*(1.-0.52*smoothstep(.07,reach,u));
    let tip = max(-.164-u,u-reach+.95*x);
    return max(vec2(edge,edge+width*.38),vec2(tip,tip+width*.47));
}

// The ray enters a recessed bay before meeting the side jamb or ceiling.
// The texture already contains the blind slats, sill and desk silhouettes.
fn office(panel: vec2<f32>, eye: vec3<f32>, n: vec3<f32>, light: f32) -> f32 {
    let sideways = dot(eye,vec3(n.z,0.,-n.x));
    let slope = vec2(-sideways*.59,eye.y*.25)/max(.12,dot(n,eye));
    let inset = panel + slope*.31;
    let reveal = min(inset-vec2(.09,.14),vec2(.89,.78)-inset);
    let glass = smoothstep(-.043,.03,min(reveal.x,reveal.y));
    let ceiling = smoothstep(.018,.095,.14-inset.y);
    return mix(.29+.42*ceiling+.31*light,1.,glass);
}

// The top half of the district atlas contains two continuous street fronts.
// Intersect a reflected view ray with the lobby walls, then the end of the avenue.
// Bound near-parallel rays so every sample stays in the intended row of the atlas.
fn facade(p: vec3<f32>, ray: vec3<f32>, blur: f32) -> vec3<f32> {
    let to_wall = (18. - p.x * sign(ray.x)) / max(0.001,abs(ray.x));
    let to_end = (117. - p.z * sign(ray.z)) / max(0.001,abs(ray.z));
    let hit = p + ray * max(0.,min(to_wall,to_end));
    let along = select(hit.x,hit.z,to_wall<to_end);
    let column = fract(along / 29. + 0.5);
    let window = vec2(0.006 + 0.988 * column, select(0.24,0.49,hit.x>0.) - clamp(hit.y*0.022,0.,0.225));
    return textureSampleLevel(district,atlas_sampler,window,blur).rgb;
}

// The unused middle-left square of the atlas spans the far intersection.
// Inset the lookup so the filtered skyline never bleeds into adjacent tiles.
fn midtown(coords: vec2<f32>, level: f32) -> vec3<f32> {
    let uv = vec2(.005,.255) + clamp(coords,vec2(0.),vec2(1.))*.3025;
    return textureSampleLevel(atlas,atlas_sampler,uv,level).rgb;
}

// Project the high-rise reflections onto the opposite side of the street.
// Fold the panorama back on itself where the reflected ray grazes the glass.
fn glass_city(p: vec3<f32>, ray: vec3<f32>, blur: f32) -> vec3<f32> {
    let wall = (24.-p.x*sign(ray.x))/max(.001,abs(ray.x));
    let end = (112.-p.z*sign(ray.z))/max(.001,abs(ray.z));
    let hit = p + ray*max(0.,min(wall,end));
    let along = select(hit.x,hit.z,wall<end);
    let u = abs(fract(along/148.+.25)*2.-1.);
    return midtown(vec2(u,1.-max(0.,hit.y)/96.),blur);
}

// One travelling pair of crests per wet patch. Keep the whole ripple
// inside its cell and let the impact point move on the next cycle.
fn rain(point: vec2<f32>, time: f32) -> vec2<f32> {
    let cell = floor(point);
    let seed = fract(dot(cell,vec2(0.75488,0.56984)) + 0.173*cell.x*cell.y);
    let cycle = time * (0.48 + seed*0.32) + seed*19.;
    let age = fract(cycle);
    let phase = cell + floor(cycle);
    let jitter = fract(vec2(dot(phase,vec2(0.39,0.81)),dot(phase,vec2(0.67,0.29))));
    let q = fract(point)-0.5 + 0.44*(jitter-0.5);
    let radius = length(q);
    let crest = radius-0.36*age;
    let envelope = smoothstep(0.,0.12,age)*(1.-smoothstep(0.24,0.64,age));
    let wave = exp(-1450.*crest*crest) - 0.58*exp(-1350.*(crest+0.048)*(crest+0.048));
    return q/max(0.025,radius)*wave*envelope;
}

fn ground(p: vec3<f32>, tint: vec3<f32>, eye: vec3<f32>, neon: vec3<f32>, footprint: f32) -> vec3<f32> {
    // RGB packs puddle coverage and two components of baked surface slope.
    let uv = vec2(0.751,0.501) + fract(p.xz/8.)*0.248;
    let level = clamp(log2(max(1.,footprint*64.)),0.,3.);
    let road = textureSampleLevel(atlas,atlas_sampler,uv,level).rgb;
    let wet = smoothstep(0.29,0.66,road.r);
    var ripple = vec2(0.);
    if wet > 0.1 && footprint < 0.075 && p.y < 0.1 {
        ripple = rain(vec2(0.8*p.x+0.6*p.z,0.8*p.z-0.6*p.x), globals.time)*wet*(1.-smoothstep(0.026,0.075,footprint));
    }
    let slope = ripple*0.075 + (road.gb - 0.5) * mix(0.23,0.046,wet);
    let n = normalize(vec3(slope.x,1.,slope.y));
    let ray = reflect(-eye,n);
    let mirror = facade(p,ray,4.1-wet*2.6);
    let fresnel = pow(1.-clamp(dot(n,eye),0.,1.),3.);
    let x = abs(p.x);
    let side = sign(p.x);
    let lamp_z = abs(fract((p.z-1.)/20.)-0.5)*20.;
    let lamp = vec3(1.,0.59,0.28)/(1.+dot(vec2(x-10.7,lamp_z),vec2(x-10.7,lamp_z))*0.24);
    let wash = neon * exp(-0.37*abs(x-3.52)) + 0.38*lamp;
    let curb = smoothstep(0.,0.4,abs(x-11.34));
    let grit = (0.64 + road.g*0.72);
    var base = tint * (0.19 + 0.48*wash) * grit;
    // Broken headlight and taillight reflections on either side of the cabs.
    let dz = p.z + select(34.,15.5,side>0.);
    let offset = abs(x-9.6);
    let beam = abs(offset - 0.58) + slope.x*0.65;
    let headlights = select(vec3(1.,0.009,0.014),vec3(0.66,0.84,1.),dz*side>0.);
    let stripe = 1./(1. + beam*beam*22. + abs(abs(dz)-2.7)*1.9);
    let halo = headlights * stripe * (0.2 + 0.8*wet);
    let column = lamp * exp(-abs(x-10.7+slope.x*2.)*1.66);
    let glint = max(0.,dot(ripple,vec2(-side,0.42)))*(neon*0.15+0.034);
    let reflection = glint + mirror*(0.048+0.61*fresnel)*(0.22+wet) + wash*0.044
        + (column * 0.47 + halo) * (0.28+wet) * grit;
    let cab = max(offset-1.,abs(dz)-2.4);
    let pole = length(vec2(x-11.7,lamp_z)) - 0.21;
    let shade = min(cab,pole);
    if p.y>0.1 {
        let joint = abs(fract(p.xz / vec2(1.54,2.))-0.5);
        base *= 1.-0.73*smoothstep(0.488,0.498,max(joint.x,joint.y));
        return (base + 0.36*reflection) * (0.32+0.68*curb);
    }
    return (base+reflection)*(0.22+0.78*curb)*(0.029+0.971*smoothstep(-0.09,0.53,shade));
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let p = input.world_position.xyz;
    let n = normalize(input.world_normal);
    let mode = input.color.a * 8.;
    let texel = textureSample(atlas, atlas_sampler, input.uv).rgb;
    let artwork = textureSample(district, atlas_sampler, input.uv).rgb;
    let tint = input.color.rgb * input.color.rgb;
    let dist = distance(view.world_position,p);
    let neon = mix(vec3(0.12,0.34,0.56),vec3(0.74,0.37,0.13),smoothstep(-1.,1.,p.x));
    let lamp = vec3(1.,0.59,0.26) * pow(0.5 - 0.5*cos((p.z-1.)*0.314159), 5.);
    let spill = neon * (0.36+0.24*cos(p.z*0.83)) + lamp;
    let key = max(0.,dot(n,normalize(vec3(-0.3,0.8,0.55))));
    var color = tint * (vec3(0.105,0.135,0.245) + key*0.49 + spill*0.67);
    let overhead = view.clip_from_view[3][3] == 1.;
    let eye = select(normalize(view.world_position-p),vec3(0.,1.,0.),overhead);
    let footprint = max(length(dpdx(p.xz)),length(dpdy(p.xz)));
    let dial_aa = clamp(length(fwidth(input.uv))*3.7,.002,.07);
    let ray = reflect(-eye,n);
    let rim = pow(1.-clamp(dot(n,eye),0.,1.),3.);
    if abs(p.z)>170. {
        // Fold the far banks around the avenue. Above the highest spire,
        // let the last strip of cloud dissolve into the deep blue sky.
        let u = .5-sign(p.z)*p.x/108.;
        let v = (79.-p.y)/82.;
        let uv = vec2(1.-abs(fract(.5*u)*2.-1.),v);
        let plate = midtown(uv,clamp(log2(max(1.,footprint*7.)),0.,3.));
        let sky = mix(vec3(.024,.043,.083),vec3(.009,.014,.046),smoothstep(70.,125.,p.y));
        let feather = smoothstep(.0,.085,v)*(1.-smoothstep(.84,.997,v));
        return vec4(mix(sky,plate,feather),1.);
    }
    if mode > 7.5 {
        color = artwork * (1.15 + 0.14*rim);
        color += vec3(0.032,0.076,0.126)*rim;
    } else if mode > 4.5 {
        // Clearcoat reflects the same district as puddles at a narrower spread.
        let city = facade(p,ray,2.68);
        let strip = exp(-33.*abs(ray.y-0.19));
        let blue = vec3(0.25,0.68,1.);
        let spec = city*(0.087+0.56*rim) + (neon+blue)*strip*0.17;
        let metal = (city*1.85 + vec3(0.045,0.072,0.127) + 0.31*key + 0.24*spill);
        color = tint*(vec3(0.46,0.38,0.3)+0.26*spill+key*0.44) + spec + 0.047*key*key;
        if mode < 5.5 {
            color = vec3(0.003,0.007,0.018) + 0.46*spec + blue*0.038*max(0.,ray.y);
            var glass_ray = ray;
            if dist<18. {
                let tangent = normalize(vec3(n.z,.00001,-n.x));
                let up = cross(n,tangent);
                let windshield = abs(n.z)>.36;
                let pane = vec2(select(p.z,p.x,windshield),-p.y*select(1.,1.98,windshield));
                let uv = vec2(.376,.251)+fract(pane*1.92)*.123;
                let drop = textureSampleLevel(atlas,atlas_sampler,uv,clamp(log2(.44*dist),0.,3.)).rgb;
                let slope = drop.rg-.5;
                let wet = drop.b*(1.-smoothstep(8.,18.,dist));
                let micro = normalize(n+(tangent*slope.x+up*slope.y)*wet*2.1);
                glass_ray = reflect(-eye,micro);
                let glint = pow(max(0.,dot(glass_ray,normalize(vec3(.3,.93,.18)))),18.);
                color = color*(1.-.41*wet) + wet*(.23+glint)*vec3(.39,.49,.63);
            }
            color += glass_city(p,glass_ray,.68)*(.18+.73*rim)*smoothstep(-.08,.18,glass_ray.y);
        } else if mode > 6.5 {
            color = tint * metal;
        }
    } else if mode > 3.5 {
        color = ground(p,tint,eye,neon,footprint);
    } else if mode > 2.5 {
        color = tint * 3.4;
    } else if mode > 1.5 {
        if input.uv.y>0.25 && input.uv.y<0.5 && input.uv.x>0.5 && input.uv.x<0.75 {
            let dial = (input.uv - vec2(0.625,0.375))*8.;
            let hour = hand(dial,angles.x,.476,.053);
            let minute = hand(dial,angles.y,.708,.038);
            let second = hand(dial,angles.z,.771,.011);
            let brass = min(hour,minute);
            let cover = 1.-smoothstep(vec2(-dial_aa),vec2(dial_aa),brass);
            let metal = mix(vec3(.41,.17,.045),vec3(3.3,2.05,.78),cover.y);
            color = mix(texel*1.89,metal,cover.x);
            color += vec3(2.2,.17,.025)*(1.-smoothstep(-dial_aa,dial_aa,second.x));
        } else {
            let sweep = fract(input.uv.x*4. - globals.time*0.16 + floor(input.uv.y*4.)*0.27);
            color = texel * (1.72 + 0.58 * exp(-110.*(sweep-0.5)*(sweep-0.5)));
        }
    } else if mode > 0.5 {
        color = texel;
        if input.uv.y<0.25 {
            // Change occupancy at the mullions, never across a pane.
            let cells = input.uv * vec2(64.,32.);
            let bay = floor(cells);
            let block = floor((p.y-6.08)/36.48);
            let seed = floor(dot(p.xz,n.xz)*.49)*.33 + block*1.97 + n.x*3.1 + n.z*.32;
            let occupied = fract(sin(dot(bay,vec2(71.28,9.27))+seed)*811.2);
            let lit = smoothstep(.31,.85,occupied);
            let panel = fract(cells);
            let glazing = smoothstep(0.05,0.18,panel.x)*(1.-smoothstep(0.8,0.92,panel.x))
                         * smoothstep(0.09,0.17,panel.y)*(1.-smoothstep(0.74,0.83,panel.y));
            let dusk = vec3(0.094,0.17,0.32)*smoothstep(0.04,0.75,ray.y);
            // Keep masonry in shadow independent of the tenants' lights.
            let interior = office(panel,eye,n,lit);
            let exposure = mix(.83, .16+lit*1.81,glazing);
            color *= exposure*mix(1.,interior,glazing);
            let mirrored = glass_city(p,ray,1.9);
            color += glazing*(rim*(neon*.047+dusk*.41) + mirrored*(.2+.86*rim)*(1.-.46*lit));

        }
    }
    if mode<0.5 || (mode>4.5 && mode<7.5) {
        color *= 0.075+0.925*smoothstep(0.,0.59,p.y);
    }
    // Recessed grates at ±6.1 m in tools/nyc.py. Preserve the exposed
    // steel ridges where the usual contact darkening would bury them.
    if mode < 0.5 && p.y < 0.05 && abs(abs(p.x)-6.1)<0.39 && abs(abs(p.z)-14.)<0.39 {
        let q = abs(p.xz)-vec2(6.1,14.);
        let r = length(q);
        let lip = 1.-smoothstep(0.008,0.029,abs(r-0.343));
        let groove = 1.-smoothstep(0.005,0.018,abs(r-0.302));
        let iron = (0.031+0.09*lip+0.71*tint)*(0.84+0.27*q.y-0.68*groove);
        color = iron*(vec3(0.57,0.66,0.78)+0.64*spill+0.35*neon);
    }
    // Grazing sconces and recessed bronze pillars pick up warm pools at
    // the base of the arcades. The cornice leaves the upper reveal in shade.
    if abs(p.x)>14. && abs(p.z)<78. {
        let lobby = 1.-smoothstep(9.,13.,p.y);
        let vertical = p.y-3.83;
        let width = select(7.,7.5,abs(p.z)<16.);
        let center = select(sign(p.z)*36.,0.,abs(p.z)<16.);
        let ds = (fract((p.z-center)/width)-0.5)*width;
        let pooled = 1./(1.+0.98*ds*ds+0.58*vertical*vertical);
        if mode<0.5 {
            color *= 0.44+0.36*key;
            color += vec3(1.,0.45,0.14)*pooled*0.39;
            color += vec3(0.37,0.13,0.04)*exp(-abs(p.y-9.46)*1.5);
        }
        color *= 1.-lobby*0.54*smoothstep(7.2,10.1,p.y);
    }
    // A soft aureole around the illuminated dial, clipped by nearer buildings.
    if abs(p.z)>86. {
        let dial = length(p.xy-vec2(0.,27.56));
        color += vec3(0.34,0.134,0.03)*exp(-0.41*abs(dial-5.96)) * (1.-smoothstep(119.,137.,abs(p.z)));
    }
    // Haze catches cool marquees at street level and the amber crown overhead.
    let warm = vec3(0.24,0.103,0.043) * exp(-0.047*abs(p.x) - 0.078*abs(p.y-23.));
    let mist = vec3(0.018,0.042,0.097) + vec3(0.08,0.121,0.164)*exp(-abs(p.y-2.)*0.23) + warm;
    let fog = 1. - exp(-0.007*dist);
    return vec4(mix(color,mist,fog*0.93),1.);
}
