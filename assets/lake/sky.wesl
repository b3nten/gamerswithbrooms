import bevy_pbr::render::{forward_io::VertexOutput, mesh_view_bindings::{view, globals}};

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var stars: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(1) var sky_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(2) var atmosphere: texture_2d<f32>;

@group(constants::MATERIAL_BIND_GROUP) @binding(3) var<uniform> mars: vec4<f32>;

fn ares(ray: vec3<f32>, uv: vec2<f32>) -> vec3<f32> {
    let sun = mars.xyz;
    let horizon = vec3(1.61, 0.49, 0.195);
    let height = max(0., ray.y);
    let haze = exp(-8.1 * height);
    let sunset = mix(vec3(0.004, 0.007, 0.036), vec3(0.173, 0.033, 0.096), exp(-6.4 * height));
    let wind = globals.time * 0.0015;
    let field = textureSampleLevel(stars, sky_sampler, uv * vec2(4., 2.), 0.).g;
    let streaks = textureSampleLevel(stars, sky_sampler, uv * vec2(2., 7.) + vec2(wind, 0.), 0.).r;
    let drift = textureSampleLevel(stars, sky_sampler, uv * vec2(4., 13.) + vec2(2.7 * wind, 0.), 0.).r;
    // Thin streaks of ice cloud in the last light above the crater.
    let density = streaks * 0.69 + drift * 0.31;
    let dust = smoothstep(0.45, 0.99, density) * exp(-3.1 * height);
    let cloud = mix(vec3(0.77, 0.35, 0.21), vec3(0.20, 0.095, 0.15), smoothstep(0.66, 1., density));
    var sky = mix(sunset, horizon, haze) + cloud * dust;
    sky += vec3(0.68, 0.77, 1.) * field * field * smoothstep(0.15, 0.65, height);
    let angle = distance(ray, sun);
    // Cool forward scattering around the Sun seen through suspended dust.
    sky += vec3(0.21, 0.45, 0.91) * exp(-6.7 * angle) * (1. + 2.1 * dust);
    sky += vec3(1., 0.82, 0.57) * (0.006 / (0.0018 + angle * angle) + 6. * (1. - smoothstep(0.017, 0.02, angle)));

    // Resolve the globe in a tangent frame so it stays round as the camera pans.
    let axis = normalize(vec3(0.073, 0.147, -1.));
    let east = normalize(cross(axis, vec3(0., 1., 0.)));
    let north = cross(east, axis);
    let disc = vec2(dot(ray, east), dot(ray, north)) / 0.067;
    let radius = length(disc);
    var radiance = sky;
    if radius < 2.1 && dot(axis,ray)>0. {
        let normal = vec3(disc, sqrt(max(0., 1. - radius * radius)));
        let key = normalize(vec3(dot(sun,east),dot(sun,north),0.26));
        let incidence = dot(normal,key);
        let day = smoothstep(-0.12,0.23,incidence);
        let halo = vec3(0.14,0.35,0.69)*exp(-8.*abs(radius-1.))*(0.24+day);
        radiance += halo;
        if radius < 1.015 {
            // Rotate a tilted sphere inside a fixed daylight terminator.
            // Both periods divide the shader clock's one-hour wrap.
            let pole = vec2(0.28,0.96);
            let equator = dot(normal.xy,vec2(pole.y,-pole.x));
            let latitude = asin(clamp(dot(normal.xy,pole),-1.,1.));
            let globe_uv = vec2(0.317+atan2(equator,normal.z)*0.15915494,
                clamp(0.5-latitude*0.31830989,0.008,0.992));
            let ground_uv = globe_uv - vec2(globals.time/360.,0.);
            let cloud_uv = globe_uv - vec2(globals.time/300.,0.);
            let lod = clamp(log2(3600./(view.viewport.w*view.clip_from_view[1][1]))+1.4*(1.-normal.z),0.,3.);
            let surface = textureSampleLevel(atmosphere,sky_sampler,ground_uv,lod);
            let cloud = textureSampleLevel(atmosphere,sky_sampler,cloud_uv,lod).a;
            let shade = textureSampleLevel(atmosphere,sky_sampler,cloud_uv-vec2(.004,-.002),lod).a;
            let land = smoothstep(.16,.28,surface.r);
            let arid = smoothstep(.35,.98,surface.r);
            let terrain = mix(vec3(.034,.173,.059),vec3(.58,.32,.116),arid)*(.43+surface.g);
            let sea = vec3(.003,.015,.126)+vec3(.006,.235,.33)*surface.g*surface.g;
            let snow = smoothstep(1.02,1.38,abs(latitude))*smoothstep(.59,.96,surface.g);
            let albedo = mix(mix(sea,terrain,land),vec3(.85,.94,1.),snow);
            let light = max(incidence,0.);
            let glint = pow(max(0.,dot(normal,normalize(key+vec3(0.,0.,1.)))),86.);
            let planet = (albedo*(1.-.47*shade)+vec3(.95,.83,.53)*glint*(1.-land));
            let ground = planet*(.012+.12*day+light*1.6);
            let cities = vec3(2.75,1.18,.32)*surface.b*(1.-day);
            let clouds = vec3(.82,.93,1.)*(.026+.19*day+light*1.21);
            let rim = pow(1.-normal.z,2.3);
            let terra = mix(ground+cities,clouds,cloud*.95)+vec3(.08,.35,.96)*rim*(.21+1.6*day);
            radiance += (terra-.942*sky)*(1.-smoothstep(.98,1.015,radius));
        }
    }

    // A grazing meteor breaks up above the far rim. The ion trail lives
    // in sky coordinates, so the ice mirror and dome panels see it too.
    // Limit the extra work to a narrow strip while the shower is visible.
    let phase = fract((globals.time - 1.4) / 17.) * 17.;
    if phase < 5. && ray.z < -0.76 && height > 0.11 && height < 0.49 {
        let path = vec2(0.917, 0.399);
        let point = ray.xy / -ray.z - vec2(0.33, 0.398);
        let along = dot(point, path) + phase * 0.153;
        let across = dot(point, vec2(-path.y, path.x));
        if abs(across) < 0.085 && along > -0.052 && along < 0.32 {
            let age = max(0., along);
            let fade = smoothstep(0., 0.63, phase) * (1. - smoothstep(3.25, 4.68, phase));
            let flare = 0.71 + 0.29 * sin(phase*12. + 1.67*sin(phase*19.));
            let core = 1. / (1. + dot(vec2(along, across), vec2(along, across)) * 143000.);
            let wake = abs(across + age * age * (drift - 0.44) * 0.21) / (0.0012 + 0.032 * age);
            let trail = exp(-15. * age - wake * wake) * smoothstep(-0.002, 0.003, along);
            let embers = abs(across + 0.127 * along - 0.001);
            let split = exp(-330. * embers - 24. * abs(along - 0.039)) * smoothstep(0.017, 0.043, along);
            let fire = vec3(1., 0.47, 0.17) * (trail * 3.8 + split * 1.7);
            let plasma = vec3(0.56, 0.84, 1.) * 13. * core * core + vec3(1., 0.57, 0.24) * 3.3 * core;
            radiance += (plasma * flare + fire) * fade;
        }
    }
    return radiance;
}

fn eclipse(ray: vec3<f32>, uv: vec2<f32>) -> vec3<f32> {
    let h = max(ray.y, 0.);
    let d = distance(ray, mars.xyz);
    let arm = d - .052;
    let haze = exp(-10.8 * h);
    let scatter = exp(-8.1 * max(0., arm));
    let night = mix(vec3(.006,.009,.043), vec3(.087,.059,.197), exp(-3.8*h));
    var sky = night + vec3(2.46,.566,.094) * haze + vec3(.62,.17,.027) * scatter;
    let field = textureSampleLevel(stars, sky_sampler, uv * vec2(4.,2.), 0.).g;
    sky += vec3(.63,.72,1.) * field*field * smoothstep(.18,.54,h);

    // Backlight the torn lower edges of drifting volcanic ash.
    let wind = vec2(.0014,.00023) * globals.time;
    let p = ray.xz * vec2(.29,.54) / (.22 + h);
    let bank = textureSampleLevel(stars, sky_sampler, p + wind, 0.).r;
    let wisps = textureSampleLevel(stars, sky_sampler, p * vec2(2.4,5.4) + 2.3*wind, 0.).r;
    let ash = .69*bank + .31*wisps;
    let veil = smoothstep(.31,.59,ash) * smoothstep(.035,.155,h) * smoothstep(.014,.23,arm);
    let shadow = vec3(.012,.013,.048) + vec3(.185,.042,.049) * haze;
    let light = vec3(1.,.37,.13) * (.10 + .74*scatter + 1.9*haze);
    sky = mix(sky, shadow + light*(1.-smoothstep(.32,.61,ash)), .91*veil);

    // Sample the dust field around the limb. Stretch its filaments along
    // the solar wind, with slower twisting at the base of each streamer.
    if d < .255 {
        let east = normalize(cross(mars.xyz, vec3(0.,1.,0.)));
        let offset = vec2(dot(ray,east), dot(ray,cross(east,mars.xyz)));
        let radial = offset / max(length(offset), .0001);
        let time = globals.time * .005;
        let flow = radial*.115 + vec2(.31+time,.71) + arm*vec2(.14,.38);
        let braid = textureSampleLevel(stars, sky_sampler, flow, 0.).r;
        let threads = textureSampleLevel(stars, sky_sampler, flow*3.8 + vec2(.45,-4.1*time), 0.).r;
        let stream = .6*braid + .4*threads;
        let fan = exp(-max(arm,0.) * (56.-38.*stream)) * (1.-smoothstep(.12,.203,arm));
        let plasma = exp(-abs(arm)*(220.-137.*braid)) * (.62 + 2.8*threads);
        sky += vec3(1.9,.72,.16) * fan * (.28 + 1.9*stream*stream);
        sky += vec3(1.58,.32,.041) * plasma;

        // Keep the ring legible in the reduced-resolution ice reflection.
        let pixel = clamp(2./(view.viewport.w * view.clip_from_view[1][1]),.00042,.0032);
        let moon = vec3(.003,.003,.012) + vec3(.037,.008,.006)*exp(-90.*abs(arm));
        sky = mix(moon, sky, smoothstep(-pixel,pixel,arm));
        let rim = 1.-smoothstep(.00069,.00117+pixel,abs(arm-.00034));
        sky += vec3(9.,5.1,1.8) * rim * (.59+stream);
        // The last bead of direct sunlight peeks past the lunar limb.
        let glint = offset - vec2(.04264,-.02977);
        let bead = 1./(1.+dot(glint,glint)*79000.);
        sky += vec3(1.,.79,.51) * (16.*bead*bead + 1.7*bead);
    }
    return sky;
}

@fragment
fn fragment(input: VertexOutput) -> @location(0) vec4<f32> {
    let incoming = normalize(input.world_position.xyz - view.world_position);
    let glass = mars.w > 1.5;
    let normal = normalize(input.world_normal);
    let ray = select(incoming, reflect(incoming, normal), glass);
    let azimuth = atan2(ray.x, -ray.z);
    let altitude = asin(clamp(ray.y, -1., 1.));
    let uv = vec2(0.5 + azimuth * 0.15915494, 0.5 - altitude * 0.31830989);
    if mars.w < -6.5 { return vec4(eclipse(ray, uv), 1.); }
    // Project the same drifting high cloud layer onto two different skies.
    if mars.w < -2.5 {
        let p = ray.xz / (0.24 + max(0.,ray.y)) * vec2(0.24,0.47);
        let wind = vec2(0.0023,0.00031) * globals.time;
        let cloud = textureSampleLevel(stars, sky_sampler, p + wind, 0.).r;
        let lace = textureSampleLevel(stars, sky_sampler, p * 3.42 + wind * 2.9, 0.).r;
        let veil = smoothstep(0.42,0.79, cloud * 0.68 + lace * 0.32);
        let d = distance(ray,mars.xyz);
        if mars.w < -4.5 {
            let blue = mix(vec3(2.17,1.03,0.49),vec3(0.112,0.29,0.51),smoothstep(-0.06,0.68,ray.y));
            let apricot = mix(vec3(1.22,0.66,0.44),vec3(3.4,2.1,1.33),smoothstep(0.39,0.72,cloud));
            let corona = 0.027/(0.002+d*d) + 15.*(1.-smoothstep(0.021,0.023,d));
            return vec4(mix(blue,apricot,veil*0.72)+vec3(1.,0.73,0.38)*corona,1.);
        }
        if mars.w < -3.5 {
            let blue = mix(vec3(1.12,1.48,1.8), vec3(0.032,0.172,0.46), smoothstep(-0.11,0.58,ray.y));
            let cirrus = textureSampleLevel(stars,sky_sampler,p*vec2(1.9,6.7)+wind,0.).r;
            let high = smoothstep(0.51,0.8,cirrus*0.47+lace*0.53);
            let cloudbank = mix(blue, vec3(1.92,1.96,2.), veil * 0.61 + high * 0.26);
            let glare = 0.011/(0.003+d*d) + 15.*(1.-smoothstep(0.025,0.027,d));
            return vec4(cloudbank + vec3(1.,0.88,0.66) * glare,1.);
        }
        let dusk = mix(vec3(1.27,0.39,0.266),vec3(0.155,0.12,0.296), smoothstep(-0.03,0.25,ray.y));
        let night = mix(dusk,vec3(0.014,0.019,0.091),smoothstep(0.18,0.62,ray.y));
        let halo = 0.0025 / (0.006 + d*d);
        var moon = 0.;
        if d < 0.056 {
            // Keep lunar north fixed in both the main and reflected sky.
            let east = normalize(cross(mars.xyz,vec3(0.,1.,0.)));
            let south = cross(mars.xyz,east);
            let disc = vec2(dot(ray,east),dot(ray,south)) * 10.;
            let pixel = clamp(2./(view.viewport.w * view.clip_from_view[1][1]),.00018,.004);
            let level = clamp(log2(2560.*pixel),0.,4.);
            let coord = clamp(.5 + disc*.5,vec2(.016),vec2(.984));
            let maria = textureSampleLevel(atmosphere,sky_sampler,coord,level).r;
            let limb = sqrt(max(0.,1.-dot(disc,disc)));
            let surface = (.067 + .86*maria*maria)*(.84+.16*limb);
            moon = surface*(1.-smoothstep(.05-pixel*.73,.05+pixel*.73,d));
        }
        let clouds = veil * vec3(0.28,0.128,0.133) * (1.-smoothstep(0.13,0.58,ray.y));
        return vec4(night + clouds + vec3(1.,0.78,0.59)*(moon+halo)*(1.-veil*0.38),1.);
    }
    if mars.w < -1.5 {
        let wind = vec2(globals.time * 0.001, 0.);
        let cloud = textureSampleLevel(stars, sky_sampler, uv * vec2(3.,6.) + wind, 0.).r;
        let wisps = textureSampleLevel(stars, sky_sampler, uv * vec2(9.,24.) + wind, 0.).r;
        let d = distance(ray, mars.xyz);
        let dust = vec3(1.4,0.77,0.39);
        let sky = mix(dust, vec3(0.095,0.26,0.42), smoothstep(-0.09,0.74,ray.y + cloud * 0.19 - 0.1));
        let light = vec3(1.,0.69,0.32) * (0.14 / (d + 0.03) + 12. * (1. - smoothstep(0.023,0.026,d)));
        return vec4(sky + light + vec3(0.46,0.32,0.22) * smoothstep(0.51,0.87,cloud * 0.75 + wisps * 0.25),1.);
    }
    if glass {
        let fresnel = pow(1. - clamp(abs(dot(incoming, normal)), 0., 1.), 3.);
        let skyline = 0.13 + 0.04 * sin(azimuth * 13.) + 0.017 * sin(azimuth * 29.);
        let panes = mix(vec3(0.115, 0.053, 0.047), ares(ray, uv), smoothstep(skyline - 0.024, skyline + 0.024, altitude));
        let coating = vec3(0.018, 0.092, 0.15) * (0.6 + normal.y);
        return vec4(coating + panes * (0.44 + 0.56 * fresnel), 1.);
    }
    if mars.w > 0.5 { return vec4(ares(ray, uv), 1.); }
    let background = textureSampleLevel(stars, sky_sampler, uv, 0.).rgb;
    let phase = globals.time * 0.093;
    let ripple = sin(azimuth * 6. + phase + altitude * 2.3);
    let drift = 0.005 * ripple + 0.0023 * sin(azimuth * 17. - phase * 1.7);
    let height = altitude + 0.018 * sin(azimuth * 3. - phase) + 0.007 * ripple + 0.011 * sin(azimuth * 23. - phase * 0.65);
    // A second, higher sheet of violet light folds behind the green arc.
    let polar = vec2(uv.x + drift, 1. - clamp(height * 1.16, 0.001, 0.999));
    let curtain = textureSampleLevel(atmosphere, sky_sampler, polar, 0.).rgb;
    let distant = textureSampleLevel(atmosphere, sky_sampler, vec2(uv.x - drift * 0.85 + 0.073, 1. - clamp(height * 0.88, 0.001, 0.999)), 0.).rgb;
    let intensity = 0.83 + 0.16 * sin(phase * 1.6 + azimuth * 9.) + 0.095 * sin(phase * 2.1 - azimuth * 24.);
    let veil = mix(vec3(0.44, 1.21, 1.07), vec3(1.49, 0.74, 1.34), smoothstep(0.23, 0.52, altitude));
    let violet = vec3(0.61, 0.13, 0.87) * distant.g * distant.g;
    let radiance = (curtain * curtain * veil + violet) * intensity * smoothstep(0.08, 0.2, altitude);
    return vec4(background + radiance * (1. - background), 1.);
}
