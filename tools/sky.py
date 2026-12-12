from math import pi, tau
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates


WIDTH = 4096
HEIGHT = WIDTH // 2
SCALE = WIDTH / tau
MOON_AZ, MOON_ALT, RADIUS = .29, .225, .042
OUT = Path(__file__).resolve().parents[1] / 'assets' / 'lake' / 'sky.png'


def smooth(lo, hi, x):
    t = np.clip((x-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)


def rgb(*channels):
    return np.array(channels, np.float32)


def light(level, *color):
    return level[..., None]*rgb(*color)


def noise(rng, x, y, cols, rows, octaves=1, gain=.6):
    result = 0
    for i in range(octaves):
        w, h = cols << i, rows << i
        grid = rng.standard_normal((h, w), dtype=np.float32)
        result += (2*gain**i)*map_coordinates(grid, (y*h, x*w), order=3,
                                             mode='grid-wrap', prefilter=False)
    return result


def moon_surface(x, y):
    rng = np.random.default_rng(679)
    r2 = x*x + y*y
    z = np.sqrt(np.maximum(0, 1-r2))
    u, v = .31*x+.5, .31*y+.5
    def rock(n):
        return noise(rng, u, v, n, n, 4, .7)

    seas = [(-.73, .05, .20, .38), (-.55, .22, .18, .18),
            (-.33, .43, .35, .27), (-.22, .77, .38, .06),
            (.27, .42, .21, .19), (.46, .15, .24, .18),
            (.76, .31, .125, .14), (.65, -.07, .14, .16),
            (.42, -.24, .13, .10), (.05, .035, .09, .10),
            (-.33, -.18, .22, .17), (-.56, -.39, .13, .12)]
    basin = np.minimum.reduce([np.hypot((x-a)/w, (y-b)/h) for a,b,w,h in seas])
    maria = smooth(1.24, .73, basin + .15*rock(14) + .06*rock(41))
    albedo = 233 - 45*maria + 4*rock(7) + 5*rock(28) + 3*rock(72)
    for a, b, size in [(.01,-.70,.05), (-.34,.14,.041), (-.62,.10,.025),
                       *rng.uniform([-.9,-.9,.006], [.9,.9,.022], (60,3))]:
        d = np.hypot(x-a, y-b)/size
        albedo += 18*np.exp(-((d-1)/.45)**2) - 23*np.exp(-(d/.69)**2)
        if size > .03:
            angle = np.arctan2(y-b, x-a)
            for phi in rng.uniform(-pi, pi, 26):
                albedo += 15*np.exp(-d/8 - (d*np.sin(angle-phi)/.24)**2)
    albedo *= .83 + .17*z**.6
    return light(albedo, 1.02, 1, .958) + rgb(6, 11, 21)


def galaxy(az, alt):
    rng = np.random.default_rng(283)
    tilt = .83
    a = az+.19
    x, y, z = np.sin(a)*np.cos(alt), np.sin(alt), np.cos(a)*np.cos(alt)
    across = np.arcsin(np.clip(x*np.cos(tilt)+y*np.sin(tilt), -1, 1))
    along = np.arctan2(y*np.cos(tilt)-x*np.sin(tilt), z)
    band = np.abs(across) < .62
    u, v = along[band]/tau, across[band]
    def dust(n, k):
        return noise(rng, u, v*.6, n, max(5, n//3), k)

    v = v + .022*dust(13, 4)
    knots = dust(25, 6)
    strands = dust(80, 5)
    fine = dust(245, 4)
    luminous = np.exp(-.5*(v/.165)**2) * (.72+.28*np.cos(tau*u-.62))
    core = np.exp(-.5*(v/.073)**2) * (1+.32*knots+.15*strands)
    rift = np.exp(-((v+.023*dust(20,5)+.008*strands)/.038)**2)
    rift *= .7+.4*smooth(-1,1.5,dust(18,5))
    shadow = smooth(-.53, 1.6, dust(62, 5)+.23*fine)
    strength = luminous * np.maximum(0, .69+.12*knots+.12*strands+.12*fine+core)
    strength *= (1-.75*rift)*(1-.58*shadow)*smooth(.62,.44,np.abs(across[band]))
    color = np.zeros(across.shape+(3,), np.float32)
    color[band] = light(strength, 13, 16, 22) + light(strength*core, 4, 1, -2)
    density = np.zeros_like(across)
    density[band] = strength
    return color, density


def stars(density):
    rng = np.random.default_rng(949)
    h, w = density.shape
    x = rng.uniform(0, w, 475000)
    y = np.arccos(rng.random(len(x)))*SCALE
    keep = rng.random(len(x)) < .045 + .38*density[y.astype(int), x.astype(int)]
    x, y = x[keep]-.5, y[keep]-.5
    n = len(x)
    mag = np.minimum(360, 11*rng.random(n)**-.53)
    temperature = rng.uniform(-1, 1, n)
    tint = rgb(.87, .93, 1)+light(temperature**3, .26, .045, -.28)
    image = np.zeros((h,w,3), np.float32)
    aspect = np.maximum(.045, np.sin((y+.5)/SCALE))
    for bright in (False, True):
        for pole in (False, True):
            ix = (mag>85) == bright
            ix &= (aspect<.4) == pole
            size = 7 if bright else 2
            span = size*(8 if pole else 2)
            row, col = np.mgrid[-size:size+1, -span:span+1].reshape(2,-1)
            i = np.rint(x[ix]).astype(int)[:,None] + col
            j = np.rint(y[ix]).astype(int)[:,None] + row
            d2 = ((i-x[ix,None])*aspect[ix,None])**2 + (j-y[ix,None])**2
            m = mag[ix,None]
            psf = np.exp(-.5*d2/(.43+.00086*m)**2)
            if bright:
                psf += .082*np.exp(-d2/6) + .018*np.exp(-d2/19)
            np.add.at(image, (j.clip(0,h-1), i%w), (psf*m)[...,None]*tint[ix,None])
    return image


def cirrus(az, alt, distance):
    rng = np.random.default_rng(84)
    u, v = np.broadcast_arrays(az/tau, .24*np.log(.087+alt))
    def wind(w, h, n):
        return noise(rng, u, v, w, h, n, .58)

    u = u+.003*wind(12, 8, 3)
    v = v+.024*wind(8, 5, 4)+.009*wind(32, 13, 4)
    cover = wind(14, 9, 3)
    filaments = wind(44, 32, 6)
    broken = wind(89, 44, 5)
    veil = smooth(.19, 3.2, cover+.75*filaments+.56*broken)
    veil *= np.exp(-((alt-.127)/.131)**2)
    v = v+.05*wind(7, 4, 3)
    streaks = smooth(.24, 3.5, wind(25, 46, 6)+.5*wind(62, 30, 4))
    veil += .55*streaks*np.exp(-((alt-.206)/.175)**2)
    veil *= smooth(-.03,.065,alt)*smooth(.55,.4,alt)*smooth(.04,.115,distance)
    edge = np.clip(-np.gradient(veil, axis=0), -.15, .15)
    glow = np.exp(-distance/.4)
    return veil, light((veil+1.8*edge)*(.62+glow*1.55), 26, 30, 33)


def panorama():
    az = ((np.arange(WIDTH, dtype=np.float32)+.5)/SCALE-pi)[None,:]
    alt = (pi/2-(np.arange(HEIGHT, dtype=np.float32)+.5)/SCALE)[:,None]
    e = np.hypot(alt, .024)
    sky = (rgb(5, 10, 27) + light(np.exp(-e/.54), 13, 34, 56)
           + light(np.exp(-e/.135), 57, 84, 92)
           + light(np.exp(-(e/.074)**2), 33, 14, 6))
    sky = sky + light((.5+.5*np.cos(3*az+1.7))*np.exp(-(alt/.117)**2), 18, -3, 5)
    upper = slice(0, HEIGHT//2)
    way, density = galaxy(az, alt[upper])
    night = way+stars(density)
    del way, density
    region = slice(int((pi/2-.95)*SCALE), int((pi/2+.56)*SCALE))
    a, b = az-MOON_AZ, alt[region]
    forward = np.cos(a)*np.cos(b)
    distance = np.arccos(np.clip(np.sin(b)*np.sin(MOON_ALT)+forward*np.cos(MOON_ALT), -1, 1))
    d = np.maximum(0, distance-RADIUS)
    sky[region] += (light(np.exp(-distance/.167), 57, 81, 101)
                    + light(np.exp(-d/.045), 57, 53, 45)
                    + light(np.exp(-d/.007), 41, 42, 43))*smooth(.72, .5, distance)[...,None]
    clouds = slice(int((pi/2-.56)*SCALE), HEIGHT//2+24)
    near = distance[clouds.start-region.start:clouds.stop-region.start]
    veil, highlights = cirrus(az, alt[clouds], near)
    sky[clouds] += highlights
    extinction = smooth(.023, .27, alt[upper])**.65
    night *= extinction[...,None]
    night[clouds.start:] *= ((1-.73*veil[:-24])*smooth(.05, .34, near[:-24]))[...,None]
    sky[upper] += night
    disc = distance < RADIUS+.002
    x = (np.sin(a)*np.cos(b))[disc]/np.sin(RADIUS)
    y = (np.sin(b)*np.cos(MOON_ALT)-forward*np.sin(MOON_ALT))[disc]/np.sin(RADIUS)
    alpha = smooth(RADIUS+.0012, RADIUS-.0012, distance[disc])
    sky[region][disc] += alpha[:,None]*(moon_surface(x,y)-sky[region][disc])
    return sky


if __name__ == '__main__':
    pixels = panorama()
    tile = np.random.default_rng(932).random((32, 32), dtype=np.float32)
    pixels += np.tile(tile, (HEIGHT//32, WIDTH//32))[...,None]
    Image.fromarray(pixels.clip(0, 255).astype(np.uint8)).save(OUT, compress_level=9)
