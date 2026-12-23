"""How Lord Boba moves, and what that does to the tea and pearls inside him. Needs only numpy.

The tea is linear sloshing theory for an upright cylinder: its surface is a sum of standing waves,
each a Bessel function across the cup, each swinging at w^2 = g k tanh(k h) with some damping. What
drives them is the push the tea feels from inside the cup, gravity minus the cup's acceleration, so it
piles up against a wall when he tips, goes slack while he is in the air, and is thrown about when he lands.
When he turns, the tea is dragged round late, dishes in the middle, and swirls on after he stops.

The pearls are small heavy balls riding along the cup's wall. They have weight, drag towards the
moving tea, and bump into each other. Each is also pulled gently towards where it started,
which is a cheat, but it lets the loop close.

He runs in slow motion: G is what gives a hop of his height his time in the air, and everything uses it.
"""
import math, random

import numpy as np

CUP_H, R_BOTTOM, R_TOP = 1.9, 0.62, 0.9
LEVEL = 1.5                          # how high the tea stands at rest
G = 14.0
AIR, HOP = 0.48, G * 0.48 ** 2 / 8   # seconds in the air, and the height that takes
CROUCH = 0.3
SECONDS = {"napping": 4.8, "daydreaming": 5.2, "curious": 4.4, "focused": 3.6, "thrilled": 3.1}
STEPS = 240                          # simulation steps a second
TAU = 2 * math.pi


def times(mood):
    """When each frame is taken. The hop gets more frames than the settling after it."""
    if mood == "thrilled":
        return [i / 20 for i in range(24)] + [1.2 + i * 1.9 / 20 for i in range(20)]
    n = 32 if mood == "napping" else 40
    return [i * SECONDS[mood] / n for i in range(n)]


def cup_r(z):
    return R_BOTTOM + (R_TOP - R_BOTTOM) * z / CUP_H


def smooth(x):
    x = min(max(x, 0), 1)
    return x * x * (3 - 2 * x)


def motion(mood, t):
    """His pose at t seconds, in a loop. Angles in degrees."""
    T = SECONDS[mood]
    t %= T
    a = t / T * TAU
    p = dict(x=0, lift=0, stretch=1, yaw=0, roll=0, pitch=0, cap=0, hands=(0, 0))
    if mood == "focused":                            # rocks from foot to foot, twice a loop, looking about
        beat = math.sin(2 * a)
        p.update(yaw=17 * math.sin(a), roll=6 * beat, x=0.07 * beat, lift=0.035 * (1 - math.cos(4 * a)),
                 hands=(0.12 * max(beat, 0), 0.12 * max(-beat, 0)))
    elif mood == "napping":
        p.update(yaw=-10, roll=5 + 1.6 * math.sin(a), pitch=3, stretch=1 + 0.022 * math.cos(a), hands=(-0.18 + 0.03 * math.cos(a),) * 2)
    elif mood == "daydreaming":                      # floats, in a slow figure of eight
        p.update(yaw=-10 + 13 * math.sin(a), x=0.1 * math.sin(a), roll=5 * math.sin(a + 0.6), lift=0.1 + 0.07 * math.sin(2 * a), hands=(-0.05, -0.05))
    elif mood == "curious":                          # tips one way for a look, then quickly the other
        k = smooth((t / T - 0.05) / 0.17) - smooth((t / T - 0.55) / 0.17)
        p.update(yaw=-14 + 34 * k, roll=-6 + 13 * k, x=0.05 * (2 * k - 1), pitch=4, hands=(0, 0.3 * k))
    elif mood == "thrilled":                         # crouch, a full turn in the air, land, settle
        up, down = (t - CROUCH) / AIR, t - CROUCH - AIR
        fly = min(max(up, 0), 1)
        lean_in = math.sin(min(t / (CROUCH + AIR), 1) * math.pi)
        p["lift"] = HOP * 4 * fly * (1 - fly)
        p["yaw"] = 360 * smooth((t - CROUCH * 0.7) / (AIR + CROUCH * 0.7))
        p["x"], p["roll"] = -0.1 * lean_in, -9 * lean_in
        if up < 0:
            p["stretch"] = 1 - 0.13 * math.sin(t / CROUCH * math.pi) ** 2
        elif down < 0:
            p["stretch"] = 1 + 0.06 * math.sin(fly * math.pi)
        else:                                        # he jiggles as he lands, and rocks back
            fade = max(1 - down / (T - CROUCH - AIR), 0)
            p["stretch"] = 1 - 0.15 * math.exp(-4.5 * down) * math.sin(down * 13) * fade
            p["roll"] += 5 * math.exp(-2.6 * down) * math.sin(down * 7.5) * fade
        late = min(max((t - CROUCH - 0.08) / (AIR + 0.12), 0), 1)          # the crown leaves late and lands late
        p["cap"] = 0.1 * math.sin(late * math.pi) ** 2
        p["hands"] = (0.5 * math.sin(fly * math.pi),) * 2
    return p


# ------------------------------------------------------------------ the tea
def bessel(m, x):
    """J0 or J1, from Bessel's integral."""
    s = (np.arange(48) + 0.5) * math.pi / 48
    return np.cos(m * s - np.multiply.outer(np.asarray(x, float), np.sin(s))).mean(-1)


RADIUS = cup_r(LEVEL)
# (order, wave number, share of a tilted flat surface or a dished one that this wave makes up, damping)
WAVES = [(1, 1.8412 / RADIUS, 1.4386 * RADIUS, 0.075), (1, 5.3314 / RADIUS, -0.2107 * RADIUS, 0.09), (0, 3.8317 / RADIUS, -0.338 * RADIUS ** 2, 0.07)]


def felt(mood, t):
    """Gravity as the tea feels it from inside the cup, by finite differences of the cup's middle."""
    h = 0.028                                        # also softens the jolt of leaving and landing

    def middle(t):
        p = motion(mood, t)
        r = math.radians(p["roll"])
        z = 0.8 * p["stretch"]
        return np.array([p["x"] + z * math.sin(r), p["lift"] + z * math.cos(r)])

    ax, az = (middle(t + h) - 2 * middle(t) + middle(t - h)) / h ** 2
    p = motion(mood, t)
    r, q = math.radians(p["roll"]), math.radians(p["pitch"])
    down = -G - az
    side = -ax * math.cos(r) - down * math.sin(r)    # across him, along x
    return np.array([side, down * math.sin(q)]), ax * math.sin(r) - down * math.cos(r)


def surface(state, r, a):
    """Height of the tea above rest, at distance r and angle a."""
    amp = state["amp"]
    out = (amp[0, 0] * np.cos(a) + amp[0, 1] * np.sin(a)) * bessel(1, WAVES[0][1] * r)
    out = out + (amp[1, 0] * np.cos(a) + amp[1, 1] * np.sin(a)) * bessel(1, WAVES[1][1] * r)
    out = out + amp[2, 0] * bessel(0, WAVES[2][1] * r)
    return 0.3 * np.tanh(out / 0.3)                  # it can't leave the cup


def simulate(mood):
    """Run the loop until it repeats, then return the state of the tea and pearls at each frame."""
    T, dt = SECONDS[mood], 1 / STEPS
    n = round(T * STEPS)
    push = [felt(mood, i * dt) for i in range(n)]
    turn = np.unwrap(np.radians([motion(mood, i * dt)["yaw"] for i in range(n)]))
    rate = np.gradient(np.concatenate([turn, turn[:1] + (TAU * round((turn[-1] - turn[0]) / TAU))]), dt)[:n]
    amp, vel = np.zeros((3, 2)), np.zeros((3, 2))
    angle = spin = stir = 0.0
    home, size = rest()
    pos, mov = home.copy(), np.zeros_like(home)      # along the wall: angle, height
    wall = lambda z: cup_r(z) - 0.05
    laps, takes, track = 5, {round(t * STEPS): k for k, t in enumerate(times(mood))}, []
    for step in range(laps * n):
        i = step % n
        side, weight = push[i]
        if step == (laps - 1) * n:
            angle, begin = 0.0, pos.copy()
        if step >= (laps - 1) * n and i in takes:
            track.append(dict(amp=amp.copy(), spin=angle, pearls=pos.copy(), at=i / n))
        # the swirl: the cup's wall drags the tea round
        spin += (rate[i] - spin) * dt / 0.55
        angle += spin * dt
        # the waves
        for w, (order, k, share, damp) in enumerate(WAVES):
            depth = k * math.tanh(k * LEVEL)
            drive = side * share if order else np.array([spin ** 2 * share - 0.028 * (weight - G), 0])
            swing = math.sqrt(depth * G)
            damp *= 1 + 6 * float((amp[w] ** 2).sum()) / 0.3 ** 2       # steep waves break, and lose their energy
            vel[w] += (depth * drive - depth * max(weight, 0) * amp[w] - 2 * damp * swing * vel[w]) * dt
            amp[w] += vel[w] * dt
        # what a landing stirs up: rolls that carry pearls up one side and down the other
        stir += (0.032 * max(weight - 1.5 * G, 0) + 0.03 * np.hypot(*side) - 1.6 * stir) * dt
        # the tea's speed along the wall, at each pearl
        a, z = pos.T
        r = wall(z)
        flow = np.stack([spin * r, np.zeros_like(z)], 1)
        for w, (order, k, _, _) in enumerate(WAVES[:2]):
            edge = float(bessel(1, k * RADIUS))
            deep = np.cosh(k * z) / math.sinh(k * LEVEL)
            flow[:, 0] += (-vel[w, 0] * np.sin(a) + vel[w, 1] * np.cos(a)) * edge * deep / (k * r)
            flow[:, 1] += (vel[w, 0] * np.cos(a) + vel[w, 1] * np.sin(a)) * edge * np.sinh(k * z) / math.sinh(k * LEVEL)
        for m, phase, much in ((2, 0.9, 1.0), (3, 2.3, 0.7)):
            flow[:, 0] -= much * stir * math.pi / LEVEL * r / m * np.cos(math.pi * z / LEVEL) * np.sin(m * a + phase)
            flow[:, 1] += much * stir * np.sin(math.pi * z / LEVEL) * np.cos(m * a + phase) * 2
        # weight less buoyancy, relative to what holds each one up at rest; drag; the pull home
        heavy = np.stack([-side[0] * np.sin(a) + side[1] * np.cos(a), np.full_like(z, G - weight)], 1) * 0.35
        back = home - pos
        back[:, 0] = ((back[:, 0] + math.pi) % TAU - math.pi) * r
        pull = 9 + 40 * smooth((i / n - 0.55) / 0.3) * (mood == "thrilled")
        mov += (heavy + (flow - mov) / 0.12 + pull * back) * dt
        pos[:, 0] += mov[:, 0] / r * dt
        pos[:, 1] += mov[:, 1] * dt
        # bumps, with each other, the floor and the surface
        a, z = pos.T
        r = wall(z)
        gap = (a[:, None] - a[None] + math.pi) % TAU - math.pi
        dx, dz = gap * (r[:, None] + r[None]) / 2, z[:, None] - z[None]
        far = np.hypot(dx, dz) + np.eye(len(z))
        over = np.clip((size[:, None] + size[None]) * 0.93 - far, 0, None) * (1 - np.eye(len(z)))
        nudge = np.stack([(over * dx / far).sum(1), (over * dz / far).sum(1)], 1) * 0.3
        pos[:, 0] += nudge[:, 0] / r
        pos[:, 1] += nudge[:, 1]
        mov += nudge / dt * 0.12
        top = LEVEL + surface(dict(amp=amp), np.full(len(z), RADIUS), pos[:, 0]) - size
        low = 0.07
        mov[:, 1] = np.where(pos[:, 1] < low, np.abs(mov[:, 1]) * 0.4, mov[:, 1])
        pos[:, 1] = np.clip(pos[:, 1], low, top)
    drift = pos - begin
    drift[:, 0] = (drift[:, 0] + math.pi) % TAU - math.pi
    for s in track:                                  # whatever is left over is spread along the loop
        s["pearls"] = s["pearls"] - drift * s["at"]
        s["spin"] -= angle * s["at"] - TAU * round(angle / TAU) * s["at"]
    return track, size, float(np.abs(drift * [0.8, 1]).max())


def rest():
    """Where the pearls lie when he is still: heaped at the bottom, with a few floating higher."""
    rng, placed = random.Random(8), []
    for _ in range(14000):
        z = 0.08 + 1.05 * rng.random() ** 2
        a, r = rng.random() * TAU - math.pi, 0.088 + 0.022 * rng.random()
        if z > 0.62 and rng.random() > 0.05:
            continue
        d = cup_r(z)
        if abs(a + math.pi / 2) < 0.4 and z > 0.85:  # not over his mouth
            continue
        if all(math.hypot(((a - b + math.pi) % TAU - math.pi) * d, z - y) > (r + q) * 0.95 for b, y, q in placed):
            placed.append((a, z, r))
    got = np.array(placed)
    return got[:, :2], got[:, 2]


if __name__ == "__main__":
    for mood in SECONDS:
        track, size, drift = simulate(mood)
        edge = np.array([surface(s, np.array(RADIUS), np.array([0, math.pi, -math.pi / 2])) for s in track])
        z = np.array([s["pearls"][:, 1] for s in track])
        print("%-12s %d frames, %d pearls; surface %+.2f to %+.2f; pearls travel up to %.2f, typically %.2f; loop error %.3f"
              % (mood, len(track), len(size), edge.min(), edge.max(), np.ptp(z, 0).max(), np.median(np.ptp(z, 0)), drift))
