"""Rusted Park appearance for the 17 games built by the shared builders.

Stage 1 of STYLE_REVIEW.md: one park skyline for every scene, a theme attraction
per game, the accepted lighting profiles and the worn-surface library on plain
world surfaces. Gameplay objects, triggers, colliders and transforms stay as built.

skyline(...) replaces the old hills-and-mast backdrop; reserve_common.scenery calls it.
dress(mod, slug) is called by the three shared finish functions before writing.
"""
import json
import math
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MODELS = HERE.parent / 'models'
sys.path.insert(0, str(ROOT / 'tools'))
from pmgen import *

# Base palette of ART_DIRECTION.md as tints for distant, untextured silhouettes.
# Darker than the albedo swatches: they sit in fog behind the play area.
CHARCOAL = (.13, .16, .17, 1)
TEAL_DIM = (.15, .30, .30, 1)
RED_OLD = (.40, .17, .16, 1)
CREAM = (.55, .50, .39, 1)
PLUM = (.29, .20, .33, 1)
IRON = (.33, .19, .12, 1)
INK = (.05, .05, .06, 1)

# ART_DIRECTION.md, «Первое распределение профилей».
PROFILES = {
    'balloon-pop': 'rust-dusk', 'barrel-alley': 'overcast-day', 'ferris-hold': 'rust-dusk',
    'ghost-train': 'fog-night', 'teacups': 'neon-night',
    'lost-and-found': 'damp-service', 'counterfeit-mascots': 'neon-night', 'shadow-theatre': 'fog-night',
    'midnight-parade': 'neon-night', 'crossed-wires': 'damp-service', 'boiler-jackpot': 'damp-service',
    'broken-clock': 'fog-night', 'emergency-exit': 'overcast-day', 'last-sale': 'rust-dusk',
    'closing-time': 'neon-night', 'false-alarm': 'neon-night', 'trap-operators': 'damp-service',
}
# Lamp colours of core_style.LIGHTS, by profile.
LAMP = {'neon-night': (.76, .81, 1, 1), 'rust-dusk': (1, .67, .36, 1), 'overcast-day': (1, .83, .57, 1),
        'fog-night': (.77, .86, 1, 1), 'damp-service': (.78, .94, .86, 1)}
FLOOR = {'neon-night': 'wet_asphalt', 'damp-service': 'wet_asphalt', 'rust-dusk': 'cracked_concrete',
         'overcast-day': 'cracked_concrete', 'fog-night': 'cracked_concrete'}

# Plain world surfaces only, by object name. Anything whose colour carries a rule
# (zones, homes, routes, gates, cup floors, tokens, marks) is deliberately absent.
SURFACES = {
    'PrivacyWall': 'paint_teal', 'BackWall': 'paint_teal_heavy', 'AnswerLockPartition': 'paint_plum',
    'ScreenWall': 'paint_teal', 'SideWall': 'paint_teal', 'EndWall': 'paint_teal_heavy',
    'MazeWall': 'paint_cream', 'WaitingPartition': 'old_wood', 'RidePartition': 'old_wood',
    'RideBayWall': 'old_wood', 'RouteDivider': 'old_wood', 'LaneWall': 'old_wood',
    'QueueRail': 'rust_iron', 'ClosedKiosk': 'paint_plum', 'KioskAwning': 'paint_cream',
    'Fence': 'old_wood', 'PrizeStall': 'paint_red', 'StallRoof': 'paint_cream',
    'SideRail': 'rust_iron', 'GantryPost': 'rust_iron', 'Boiler': 'rust_iron', 'Chimney': 'rust_iron',
    'WheelStand': 'rust_iron', 'Spoke': 'rust_iron', 'RearLip': 'rust_iron',
    'HandleLink': 'rust_iron', 'HandleOuter': 'rust_iron', 'TrainDeck': 'old_wood', 'BoardingDeck': 'old_wood',
}
FLOORS = ('Floor', 'BoothFloor', 'Plaza', 'Fairground', 'Uphill')
# Side walls fill half of every booth frame; they carry the profile accent (frames of 2026-11-22: all-teal booths).
SIDE_WALLS = ('PrivacyWall', 'SideWall')
WALL_ACCENT = {'neon-night': 'paint_plum', 'damp-service': 'paint_teal_heavy', 'fog-night': 'paint_cream',
               'rust-dusk': 'paint_red', 'overcast-day': 'paint_cream'}

# Theme attraction per game and the side the players mostly face (+1: +Z, -1: -Z).
HEROES = {
    'ghost-train': ('tunnel', 1), 'balloon-pop': ('big_top', 1), 'barrel-alley': ('barrel_stack', 1),
    'ferris-hold': ('coaster', -1), 'teacups': ('teapot', 1), 'lost-and-found': ('gate', 1),
    'counterfeit-mascots': ('mascot_head', 1), 'shadow-theatre': ('theatre', 1), 'midnight-parade': ('big_top', 1),
    'crossed-wires': ('pylon', 1), 'boiler-jackpot': ('boiler_house', 1), 'broken-clock': ('clock_tower', 1),
    'emergency-exit': ('gate', 1), 'last-sale': ('drop_tower', 1), 'closing-time': ('wheel', 1),
    'false-alarm': ('siren_tower', 1), 'trap-operators': ('press_tower', 1),
}
BACKGROUND = ('wheel', 'coaster', 'big_top', 'water_tower', 'drop_tower')
# Booth games: neutral fill on every answer screen (validated in Rusted Park Art - Mascots).
# 12 m in front of the screen: at 4–6 m the centre was three times brighter than the edges (frames 2026-11-22).
BOOTH_FILL = {'expansion': ((0, 7, -7), 7.0, 24.0), 'finale': ((0, 7, -4), 6.0, 22.0)}
# Heroes whose silhouette is short for its footprint.
HERO_SCALE = {'barrel_stack': 1.6, 'big_top': 1.4}
# Silhouette heights at scale 1 (m); background rides are scaled to stay below the theme attraction.
HEIGHT = {'wheel': 13.4, 'coaster': 12.3, 'big_top': 18.4, 'water_tower': 21.8, 'drop_tower': 30.5}


def file_asset(mod, kind, path):
    """Reuse the mod's asset for this file: two assets with one file name overwrite each other's .pmeta,
    leaving every reference to the first GUID unresolved (the builder may already use the same model)."""
    name = Path(path).name
    for a in mod.assets:
        if a.kind == kind and getattr(a, 'source', None) and Path(a.source).name == name:
            return a
    return mod.add_file_asset(kind, str(path))


class Materials:
    """Worn-surface library on cubes: unit OBJ with explicit UVs replaces LowPolyCube."""

    def __init__(self, mod):
        self.mod = mod
        self.catalog = json.loads((HERE / 'materials.json').read_text())
        self.textures, self.materials, self.surface_cube = {}, {}, None

    def get(self, name, tiling=(1, 1)):
        key = (name, tiling)
        if key not in self.materials:
            spec = self.catalog[name]
            if name not in self.textures:
                self.textures[name] = file_asset(self.mod, 'texture', HERE / spec['albedo'])
            suffix = '_'.join(f'{v:g}' for v in tiling)
            self.materials[key] = self.mod.add_material(name + '_' + suffix, self.textures[name],
                smoothness=spec['smoothness'], metallic=spec['metallic'], tiling=tiling).guid
        return self.materials[key]

    @staticmethod
    def face_size(scale):
        """U, V extent (m) of the largest face of surface_cube.obj: its X faces map U→Z, V→Y,
        Z faces U→X, V→Y, Y faces U→X, V→Z. Sorting the two largest sizes instead stretched
        the texture whenever U fell on the shorter side (Barrel Alley ramp, booth floors, 2026-11-22)."""
        x, y, z = (abs(v) for v in scale)
        thin = min((x, 0), (y, 1), (z, 2))[1]
        return ((z, y), (x, z), (x, y))[thin]

    def apply(self, ob, name):
        tile = self.catalog[name]['tile_metres']
        u, v = self.face_size(ob.scale)
        mat = self.get(name, (round(max(1, u / tile), 2), round(max(1, v / tile), 2)))
        for comp in ob.components:
            if comp.type_name != 'ModProp':
                continue
            if comp.prop('prop').raw == enc_ref(PROP_CUBE):
                if self.surface_cube is None:
                    self.surface_cube = file_asset(self.mod, 'prop', HERE / 'surface_cube.obj')
                comp.set('prop', enc_ref(self.surface_cube.guid))
            comp.set('customMaterials', enc_ref_array([mat]))
            comp.set('tintColor', enc_color((1, 1, 1, 1)))


def walk(objects):
    for ob in objects:
        yield ob
        yield from walk(ob.children)


# --- silhouettes: no collision, no shadows; pivot at ground level, front faces -Z

class Kit:
    def __init__(self, mod):
        self.mod, self.models = mod, {}

    def model(self, name):
        if name not in self.models:
            self.models[name] = file_asset(self.mod, 'prop', MODELS / (name + '.obj')).guid
        return self.models[name]

    def block(self, parent, name, pos, size, tint, rot=(0, 0, 0), mesh=PROP_CUBE):
        return parent.add(obj(name, pos=pos, scale=size, rot=rot)
                          .prop(mesh, tint=tint, collision=Collision.NONE, shadow=Shadow.OFF))

    def mesh(self, parent, name, model, pos=(0, 0, 0), scale=(1, 1, 1), tint=IRON, rot=(0, 0, 0)):
        return parent.add(obj(name, pos=pos, scale=scale, rot=rot)
                          .prop(self.model(model), tint=tint, collision=Collision.NONE, shadow=Shadow.OFF))

    def cone(self, parent, name, pos, radius, height, tint):
        # hill.obj: r ≈ 24, h 8 — a low-poly cone for roofs.
        return self.mesh(parent, name, 'hill', pos, (radius / 24, height / 8, radius / 24), tint)


def wheel(k, g, s):
    stand = k.mesh(g, 'WheelStand', 'ferris_wheel_stand', (0, 7.25 * s, 0), (s, s, s), IRON)
    rotor = g.add(obj('WheelRotor', pos=(0, 7.25 * s, 0), scale=(s, s, s)).mover(
        rotation_axis_type=MoverAxis.Z, rotation_speed=5))
    rotor.prop(k.model('ferris_wheel_rotor'), tint=RED_OLD, collision=Collision.NONE, shadow=Shadow.OFF)
    return stand


def coaster(k, g, s):
    # A ruined coaster lift: rising trestles with a broken gap in the track.
    for i in range(6):
        h = s * (.45 + .14 * i)
        k.mesh(g, f'Trestle_{i}', 'coaster_trestle', (i * 5 * s - 12 * s, 0, 0), (s, h, s), IRON)
        if i != 3:
            k.mesh(g, f'Rail_{i}', 'rail_segment', (i * 5 * s - 12 * s, 10.2 * h, 0), (s, s, s * .9),
                   RED_OLD, rot=(0, 90, -6 if i < 5 else 18))


def big_top(k, g, s):
    k.cone(g, 'TentRoof', (0, 7 * s, 0), 11 * s, 7 * s, RED_OLD)
    for i in range(12):
        a = math.tau * i / 12
        k.block(g, f'TentWall_{i}', (10 * s * math.cos(a), 3.5 * s, 10 * s * math.sin(a)),
                (5.4 * s, 7 * s, .3), CREAM if i % 2 else RED_OLD, rot=(0, -math.degrees(a) + 90, 0))
    k.block(g, 'TentPole', (0, 15 * s, 0), (.4, 4 * s, .4), IRON)
    k.block(g, 'TentFlag', (1.2 * s, 16.4 * s, 0), (2.2 * s, 1.2 * s, .1), PLUM)


def water_tower(k, g, s):
    for dx in (-1, 1):
        for dz in (-1, 1):
            k.block(g, 'Leg', (dx * 2.6 * s, 7 * s, dz * 2.6 * s), (.5, 14 * s, .5), IRON,
                    rot=(dz * 6, 0, -dx * 6))
    k.block(g, 'Tank', (0, 17 * s, 0), (8 * s, 6 * s, 8 * s), TEAL_DIM, mesh=PROP_SPHERE)
    k.cone(g, 'TankCap', (0, 19.4 * s, 0), 4 * s, 2.4 * s, IRON)


def drop_tower(k, g, s, top='drop'):
    k.block(g, 'Mast', (0, 14 * s, 0), (1.6 * s, 28 * s, 1.6 * s), IRON)
    k.block(g, 'Ring', (0, 9 * s, 0), (5 * s, 1.2 * s, 5 * s), TEAL_DIM, mesh=PROP_SPHERE)
    if top == 'siren':
        for dx in (-1, 1):
            k.block(g, 'Horn', (dx * 1.6 * s, 27 * s, -.8 * s), (1.6 * s, 1.6 * s, 3 * s), CREAM,
                    mesh=PROP_SPHERE, rot=(0, dx * 25, 0))
    elif top == 'press':
        k.block(g, 'PressHead', (0, 22 * s, 0), (6 * s, 3 * s, 6 * s), RED_OLD)
        k.block(g, 'PressArm', (3.5 * s, 25 * s, 0), (6 * s, .8 * s, .8 * s), IRON)
    k.cone(g, 'Cap', (0, 28 * s, 0), 2.2 * s, 2.5 * s, RED_OLD)


def tunnel(k, g, s):
    # Ghost-train portal: dark mouth, two pale eyes, ragged roof.
    for dx in (-1, 1):
        k.block(g, 'Tower', (dx * 8 * s, 8 * s, 0), (5 * s, 16 * s, 5 * s), PLUM)
        k.cone(g, 'TowerCap', (dx * 8 * s, 16 * s, 0), 3.4 * s, 4 * s, CHARCOAL)
    k.block(g, 'Lintel', (0, 13 * s, 0), (11 * s, 6 * s, 4 * s), PLUM)
    k.block(g, 'Mouth', (0, 5 * s, -1), (11 * s, 10 * s, 3 * s), INK)
    for dx in (-1, 1):
        k.block(g, 'Eye', (dx * 2.6 * s, 13.5 * s, -2.1 * s), (2 * s, 1.3 * s, .4), CREAM, mesh=PROP_SPHERE)
    k.block(g, 'Fang', (0, 10.4 * s, -2.1 * s), (6 * s, .8 * s, .4), CREAM, rot=(0, 0, 4))


def barrel_stack(k, g, s):
    n = 0
    for row, count in enumerate((4, 3, 2, 1)):
        for i in range(count):
            x = (i - (count - 1) / 2) * 3.1 * s
            k.mesh(g, f'Barrel_{n}', 'barrel', (x, row * 3.3 * s, 0), (3 * s, 3.3 * s, 3 * s),
                   RED_OLD if n % 3 == 0 else IRON, rot=(0, n * 37, 0))
            n += 1


def teapot(k, g, s):
    k.block(g, 'Pot', (0, 9 * s, 0), (16 * s, 12 * s, 16 * s), TEAL_DIM, mesh=PROP_SPHERE)
    k.block(g, 'Lid', (0, 15.6 * s, 0), (6 * s, 3 * s, 6 * s), CREAM, mesh=PROP_SPHERE)
    k.block(g, 'Knob', (0, 17.4 * s, 0), (1.4 * s, 1.4 * s, 1.4 * s), RED_OLD, mesh=PROP_SPHERE)
    k.block(g, 'Spout', (-10 * s, 10 * s, 0), (6 * s, 1.6 * s, 1.6 * s), TEAL_DIM, rot=(0, 0, -35))
    for i in range(5):
        a = math.pi * (i / 4 - .5)
        k.block(g, 'Handle', (8.5 * s + 3 * s * math.cos(a), 9 * s + 3 * s * math.sin(a), 0),
                (1.2 * s, 2.4 * s, 1.2 * s), CREAM, rot=(0, 0, math.degrees(a)))
    k.block(g, 'Plinth', (0, 1.5 * s, 0), (18 * s, 3 * s, 18 * s), IRON)


def gate(k, g, s):
    for dx in (-1, 1):
        k.block(g, 'GateTower', (dx * 9 * s, 9 * s, 0), (4 * s, 18 * s, 4 * s), TEAL_DIM)
        k.cone(g, 'GateCap', (dx * 9 * s, 18 * s, 0), 3 * s, 4 * s, RED_OLD)
        k.block(g, 'GateBall', (dx * 9 * s, 22.6 * s, 0), (1.2 * s,) * 3, CREAM, mesh=PROP_SPHERE)
    k.block(g, 'Arch', (0, 15 * s, 0), (14 * s, 2 * s, 2 * s), IRON)
    k.block(g, 'SignBoard', (0, 18 * s, -.4 * s), (12 * s, 4 * s, .6 * s), CREAM, rot=(0, 0, -3))
    k.block(g, 'Shutter', (0, 6.5 * s, 0), (14 * s, 13 * s, .4), CHARCOAL)


def mascot_head(k, g, s):
    """Rusted Park mascot: lop-eared rabbit with a crooked party hat and a missing button eye.
    Not round ears on a round head: against the night sky that read as a famous mouse logo (frame 2026-11-22)."""
    k.block(g, 'Plinth', (0, 3 * s, 0), (8 * s, 6 * s, 8 * s), IRON)
    k.block(g, 'Neck', (0, 8 * s, 0), (2.4 * s, 4 * s, 2.4 * s), IRON)
    k.block(g, 'Head', (0, 14 * s, 0), (11 * s, 9.5 * s, 7 * s), CREAM, mesh=PROP_SPHERE)
    k.block(g, 'Snout', (0, 12.6 * s, -3.4 * s), (4.4 * s, 3 * s, 2.4 * s), CREAM, mesh=PROP_SPHERE)
    k.block(g, 'Nose', (0, 13.4 * s, -4.6 * s), (1.3 * s, 1 * s, .8 * s), RED_OLD, mesh=PROP_SPHERE)
    k.block(g, 'Eye', (-2.3 * s, 15.6 * s, -3.2 * s), (1.6 * s, 1.6 * s, .6), INK, mesh=PROP_SPHERE)
    k.block(g, 'EyeHole', (2.3 * s, 15.6 * s, -3.2 * s), (1.6 * s, .4 * s, .6), INK, rot=(0, 0, 30))
    # One long ear upright and tilted, the other folded down over the side of the head.
    k.block(g, 'EarUp', (-2.6 * s, 22.5 * s, 0), (2.4 * s, 9 * s, 1.2 * s), CREAM, mesh=PROP_SPHERE, rot=(0, 0, 14))
    k.block(g, 'EarDown', (6.4 * s, 13 * s, 0), (2.4 * s, 8 * s, 1.2 * s), CREAM, mesh=PROP_SPHERE, rot=(0, 0, -150))
    k.cone(g, 'PartyHat', (2.4 * s, 18.4 * s, 0), 2.2 * s, 5 * s, PLUM)


def theatre(k, g, s):
    k.block(g, 'StageHouse', (0, 11 * s, 3 * s), (22 * s, 22 * s, 8 * s), PLUM)
    for dx in (-1, 1):
        k.block(g, 'Column', (dx * 9 * s, 8 * s, -1.6 * s), (2 * s, 16 * s, 2 * s), CREAM)
        k.block(g, 'Curtain', (dx * 4.4 * s, 7.5 * s, -1.2 * s), (6.8 * s, 13 * s, .6), RED_OLD)
    k.block(g, 'Pediment', (0, 18 * s, -1.6 * s), (20 * s, 4 * s, 2 * s), CREAM)
    k.cone(g, 'Dome', (0, 22 * s, 3 * s), 6 * s, 6 * s, TEAL_DIM)


def pylon(k, g, s):
    for dx in (-1, 1):
        for dz in (-1, 1):
            k.block(g, 'PylonLeg', (dx * 2.2 * s, 13 * s, dz * 2.2 * s), (.5, 27 * s, .5), IRON,
                    rot=(dz * 5, 0, -dx * 5))
    for y, w in ((10, 8), (18, 12), (25, 9)):
        k.block(g, 'CrossArm', (0, y * s, 0), (w * s, .5, .5), IRON)
        for dx in (-1, 1):
            k.block(g, 'Insulator', (dx * (w / 2 - .4) * s, (y - .9) * s, 0), (.6, 1.6 * s, .6), CREAM,
                    mesh=PROP_SPHERE)
    k.block(g, 'DangerPlate', (0, 6 * s, -1.6 * s), (2 * s, 2 * s, .2), CREAM, rot=(0, 0, 45))


def boiler_house(k, g, s):
    k.block(g, 'Shed', (0, 5 * s, 0), (16 * s, 10 * s, 10 * s), TEAL_DIM)
    k.block(g, 'ShedRoof', (0, 10.5 * s, 0), (17 * s, 1 * s, 11 * s), IRON, rot=(0, 0, 4))
    for dx, h in ((-4, 28), (4, 22)):
        k.block(g, 'Chimney', (dx * s, h / 2 * s, 2 * s), (2.4 * s, h * s, 2.4 * s), RED_OLD)
        k.block(g, 'ChimneyBand', (dx * s, (h - 1.5) * s, 2 * s), (2.8 * s, .8 * s, 2.8 * s), CHARCOAL)
    k.block(g, 'Tank', (10 * s, 4 * s, -2 * s), (7 * s, 7 * s, 7 * s), IRON, mesh=PROP_SPHERE)


def clock_tower(k, g, s):
    k.block(g, 'TowerBase', (0, 4 * s, 0), (8 * s, 8 * s, 8 * s), TEAL_DIM)
    k.block(g, 'Tower', (0, 15 * s, 0), (5.5 * s, 22 * s, 5.5 * s), CREAM)
    k.cone(g, 'Spire', (0, 26 * s, 0), 4.6 * s, 7 * s, PLUM)
    k.block(g, 'Face', (0, 21 * s, -2.9 * s), (4.6 * s, 4.6 * s, .3), CREAM, mesh=PROP_SPHERE)
    k.block(g, 'FaceRim', (0, 21 * s, -2.8 * s), (5.2 * s, 5.2 * s, .2), IRON, mesh=PROP_SPHERE)
    # Hands stopped at an impossible time; the arm hangs loose.
    k.block(g, 'HourHand', (0, 21.7 * s, -3.15 * s), (.35 * s, 1.6 * s, .1), INK, rot=(0, 0, -20))
    k.block(g, 'MinuteHand', (.4 * s, 20 * s, -3.2 * s), (.25 * s, 2.2 * s, .1), INK, rot=(0, 0, 160))


BUILD = {'wheel': wheel, 'coaster': coaster, 'big_top': big_top, 'water_tower': water_tower,
         'drop_tower': drop_tower, 'siren_tower': lambda k, g, s: drop_tower(k, g, s, 'siren'),
         'press_tower': lambda k, g, s: drop_tower(k, g, s, 'press'), 'tunnel': tunnel,
         'barrel_stack': barrel_stack, 'teapot': teapot, 'gate': gate, 'mascot_head': mascot_head,
         'theatre': theatre, 'pylon': pylon, 'boiler_house': boiler_house, 'clock_tower': clock_tower}


def place(k, parent, kind, name, x, z, s, face):
    """Group at (x, z), its -Z front turned towards the play area centre at `face`."""
    yaw = math.degrees(math.atan2(face[0] - x, face[1] - z)) + 180
    g = parent.add(obj(name, pos=(x, 0, z), rot=(0, yaw, 0)))
    BUILD[kind](k, g, s)
    return g


def skyline(mod, half_x, half_z, center_z=0, seed='park'):
    """Low berm, iron-coloured dead trees and five park silhouettes beyond them."""
    k = Kit(mod)
    rng = random.Random(seed)
    back = mod.add(obj('Backdrop'))
    for side in (-1, 1):
        for i in range(7):
            x = -half_x + 2 * half_x * i / 6
            z = -half_z + 2 * half_z * i / 6
            for px, pz in ((x, side * half_z), (side * half_x, z)):
                h = rng.uniform(.24, .34)
                back.add(obj(f'Hill_{side}_{i}_{px}', pos=(px, -1, center_z + pz), rot=(0, rng.uniform(0, 360), 0),
                             scale=(.42, h, .42))
                         .prop(k.model('hill'), tint=CHARCOAL, collision=Collision.NONE, shadow=Shadow.OFF))
        for i in range(5):
            z = center_z - half_z + 2 * half_z * i / 4
            back.add(obj(f'Tree_{side}_{i}', pos=(side * (half_x - 2), 0, z), rot=(0, i * 31 + rng.uniform(-15, 15), 5),
                         scale=(1, rng.uniform(.85, 1.2), 1))
                     .prop(k.model('dead_tree'), tint=IRON, collision=Collision.NONE, shadow=Shadow.OFF))
    mod._park_ring = (half_x, half_z, center_z)
    return back


def hero_and_skyline(mod, slug):
    """Theme attraction in front of the players plus four background rides around the ring."""
    half_x, half_z, cz = mod._park_ring
    kind, facing = HEROES[slug]
    k = Kit(mod)
    rng = random.Random(slug)
    park = mod.add(obj('ParkSkyline'))
    centre = (0, cz)
    reach = max(half_x, half_z)
    # Hero: just beyond the berm on the facing side, large enough to clear booth walls.
    hero_scale = (1.15 if reach > 40 else 1.0) * HERO_SCALE.get(kind, 1)
    place(k, park, kind, 'ThemeAttraction', 0, cz + facing * (half_z + 10 + 6 * hero_scale), hero_scale, centre)
    others = [b for b in BACKGROUND if b not in (kind, 'wheel')]
    rng.shuffle(others)
    if kind != 'wheel':
        others.insert(rng.randrange(4), 'wheel')  # the slowly turning wheel is the shared background motion
    base_angle = math.atan2(facing, 0)
    for i, ride in enumerate(others[:4]):
        a = base_angle + math.radians((70, 145, 215, 290)[i] + rng.uniform(-12, 12))
        r = reach + 24 + rng.uniform(0, 10)
        target = (20 if reach > 40 else 14) * rng.uniform(.9, 1.1)
        place(k, park, ride, f'Skyline_{ride}', r * math.cos(a), cz + r * math.sin(a),
              target / HEIGHT[ride], centre)


def lamps(mod, profile):
    """Four lampposts at the ring corners for shared, open plazas."""
    half_x, half_z, cz = mod._park_ring
    model = file_asset(mod, 'prop', MODELS / 'lamppost.obj').guid
    group = mod.add(obj('ParkLamps'))
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * (half_x - 5), cz + sz * (half_z - 5)
            yaw = math.degrees(math.atan2(-x, cz - z)) - 90
            post = group.add(obj('ParkLamp', pos=(x, 0, z), rot=(0, yaw, 0))
                             .prop(model, tint=(.28, .24, .19, 1), collision=Collision.NONE))
            post.add(obj('LampLight', pos=(.9, 4.7, 0)).light(color=LAMP[profile], intensity=1.6, radius=11))


def booth_fill(mod, family):
    (dx, dy, dz), power, radius = BOOTH_FILL[family]
    group = mod.add(obj('ScreenFill'))
    if family == 'expansion':
        from expansion_common import STATIONS as points
    else:
        from finale_common import ROOMS
        points = ROOMS
    for i, (x, z) in enumerate(points):
        group.add(obj(f'CardFill_{i}', pos=(x + dx, dy, z + dz)).light(color=(.88, .92, 1, 1),
                                                                      intensity=power, radius=radius))


def dress(mod, slug):
    """Apply stage-1 appearance. Skips art references that already chose their own look."""
    if slug not in PROFILES or mod.lighting_profile or not hasattr(mod, '_park_ring'):
        return
    profile = PROFILES[slug]
    mod.lighting_profile = str(HERE / 'lighting' / (profile + '.json'))
    mod.replace_appearance = True  # lighting only: no post-processing profile is given
    mats = Materials(mod)
    for ob in walk(mod.roots):
        name = ob.name
        if name in SIDE_WALLS:
            mats.apply(ob, WALL_ACCENT[profile])
        elif name in SURFACES:
            mats.apply(ob, SURFACES[name])
        elif name in FLOORS:
            mats.apply(ob, FLOOR[profile])
    hero_and_skyline(mod, slug)
    names = {ob.name for ob in walk(mod.roots)}
    if 'ScreenWall' in names:
        booth_fill(mod, 'expansion')
    elif 'BoothFloor' in names and slug not in ('emergency-exit',):
        booth_fill(mod, 'finale')
    elif profile != 'overcast-day':
        lamps(mod, profile)
