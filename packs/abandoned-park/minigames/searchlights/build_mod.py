"""Собирает мод Searchlights по DESIGN.md в папку WorkshopMods редактора.

Запуск из корня репозитория:  python packs/abandoned-park/minigames/searchlights/build_mod.py [имя мода] [папка WorkshopMods]
По умолчанию пишет «Searchlights» в WorkshopMods редактора. Сцену, настройки и ассеты пересобирает целиком; превью
(Data/Preview.jpg после сохранения в редакторе), Preview Image мини-игры и данные Workshop сохраняет (pmgen.Mod.write).
"""
import copy
import math
import os
import random
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "pummel-party-level-design", "scripts"))
from pmgen import *  # noqa: E402,F403
sys.path.insert(0, os.path.join(ROOT, "packs", "abandoned-park", "assets", "art-direction"))
from core_style import style_project  # noqa: E402
import navgen  # noqa: E402
import plan_view  # noqa: E402

ASSETS = os.path.join(ROOT, "packs", "abandoned-park", "assets")
WORKSHOP = r"%USERPROFILE%\AppData\LocalLow\Rebuilt Games\Pummel Party\WorkshopMods"
HERE = os.path.dirname(os.path.abspath(__file__))

ROUND = 60.0          # один раунд: выбывших не возвращаем, и сцена между раундами не сбрасывается (укрытия уже ушли)
PLAZA_R = 14.0        # пол — диск plaza_floor.obj
FENCE_R = 13.6        # кольцо щитов-заборов: внутренний край ≈ 13.45, лучи упираются в него
FENCE_N = 24          # секций по кругу (по 3.56 м)
SPAWN_R = 4.5         # общий кольцевой спавн вокруг турели

# --- турель. Лучи — Weapon Component Beam: один raycast из позиции объекта вдоль его +Z, первый коллайдер его
# останавливает. Высоты 0.45 и 1.25 м: прыжок 0.98 м (jumpSpeed 7, playerGravity 25) через пару не проносит —
# ноги выше нижнего луча значит голова в верхнем. Начало лучей (r 0.9) внутри барабана r 1.5: игрок не встанет на
# точку старта, а коллайдер, внутри которого луч начинается, луч не ловит
TURRET_R, TURRET_H = 1.5, 1.8
HEAD_R, HEAD_Y, RAY_DY = 0.9, 0.85, 0.4      # ось головы и половина расстояния между лучами
RAY_RANGE = 16.0
# лучи горят FIRE_TIME с и гаснут на BLINK с (ModFireWeapon.Update, сервер, только пока раунд идёт). Все лучи
# заведены при загрузке, значит гаснут разом: тёмное окно каждые 7 с от начала раунда — в это окно перебегают
FIRE_TIME, BLINK = 6.0, 1.0
# вращение: два кольца голов в разные стороны (Simple Animator, время с сервера — у всех игроков одинаково).
# Периоды 10 и 13 с и цикл мигания 7 с не кратны друг другу, фаза не застывает (правило PACK.md)
RIG_A_PERIOD, RIG_B_PERIOD = 10.0, 13.0
# головы ждут «в небо» (поворот −90° по X: луч бьёт вверх и никого не задевает) и опускаются по расписанию
# твином RotateAroundLocalAxis +90° — так все лучи живут с загрузки, и не нужен Set Active на оружии
RAISE_TIME = 1.0
T_A0, T_A1, T_B0, T_B1 = 2.5, 14.0, 28.0, 40.0

# --- укрытия: (имя, вид, радиус, угол°). Гнилые (плейтест 2026-10-26: «превращается в стояние за препятствиями» —
# из одного центра тень безопасна при любом числе лучей, а обрушение по таймеру раз за раунд гнало из неё слишком
# редко). Теперь в тени каждого укрытия лежит триггер: пока там кто-то стоит, укрытие краснеет и скрипит ROT_WARN с,
# уходит под пол, лежит там ROT_DOWN с и поднимается. Тень живёт секунды после того, как в неё встали, — перебегать
# надо постоянно. Восемь укрытий через 45°, соседние в ~1 с бега: пока часть лежит, остальные стоят
COVERS = [
    ("Booth_Red", "booth", 7.5, 20.0),
    ("Crates_North", "crates", 10.0, 65.0),
    ("Booth_Green", "booth", 9.0, 110.0),
    ("Booth_Yellow", "booth", 8.0, 155.0),
    ("Booth_Blue", "booth", 10.5, 200.0),
    ("Crates_South", "crates", 7.5, 245.0),
    ("Crates_West", "crates", 9.5, 290.0),
    ("TicketOffice", "office", 10.0, 335.0),
]
COVER_BOTS = "TicketOffice"   # за ней ждут боты (узел Is AI Goal)
# цикл гниения: предупреждение, провал, сколько лежит, подъём. Пока цикл идёт, объект Rot включён, и повторное
# Set Active Enabled ничего не делает (Enable не срабатывает у уже включённого объекта) — цикл не накладывается
ROT_WARN, ROT_SINK, ROT_DOWN, ROT_RISE = 3.0, 0.8, 5.0, 1.0
ROT_DEPTH = 3.4                # на сколько уходит под пол: верх кассы (3.0) ниже пола
ROT_TICK = 0.5                 # On Stay зоны тени: раз в 0.5 с проверяет, стоит ли там кто-то
FENCE_IN = 13.3                # дальний край зоны тени — у забора
BACK = {"booth": 1.2, "crates": 0.8, "office": 1.1}    # от центра укрытия до задней стенки (по футпринту коллайдера)
WIDTH = {"booth": 2.64, "crates": 2.6, "office": 2.2}  # ширина укрытия по касательной
PUNCH_PUSH, PUNCH_LIFT = 7.0, 4.5   # как в Death Carousel: отлёт ~2.5 м — хватает, чтобы вытолкнуть из тени

WARM = (1.0, 0.92, 0.7, 1.0)    # кольцо A: тёплые прожекторы сбоку барабана
COLD = (0.7, 0.85, 1.0, 1.0)    # кольцо B: холодные прожекторы сверху


def tangential_yaw(deg):
    """Поворот по Y, при котором локальная X объекта идёт по касательной к кругу в точке угла deg, а +Z — к центру."""
    return -deg - 90.0


def beam_info(color, hum_guid=None):
    """ModWeaponInfo для луча: Beam, урон 1 (без здоровья — смерть), видимый след цвета прожектора, без звука выстрела;
    гул лампы — только у одного луча головы, иначе гудит восемь источников разом."""
    w = copy.deepcopy(DEFAULT_WEAPON_INFO)
    c = {"r": color[0], "g": color[1], "b": color[2], "a": 0.9}
    w.update(weaponHitType=WeaponHit.BEAM, spawnBulletEffect=False, spawnTrailEffect=True,
             trailStartColor=c, trailEndColor=dict(c, a=0.5), trailWidth=0.3, trailLength=RAY_RANGE,
             fireSound=0, beamSound=2 if hum_guid else 0,
             customBeamSound={"m_assetGUID": {"serializedGuid": hum_guid or GUID_EMPTY}})
    w["basicInfo"]["damage"] = 1
    w["scanInfo"].update(range=RAY_RANGE, beamDamageCooldown=0.1, shotCount=1, weaponSpreadType=0)
    return w


def build(name: str, workshop: str = WORKSHOP) -> str:
    rng = random.Random("searchlights")
    mod = Mod(name, description="Rusted Park: the searchlight beams kill at a touch. Hide in the shadow of a kiosk — but a "
                                "kiosk you hide behind creaks, turns red and sinks in 3 seconds, so keep moving. Last one "
                                "standing wins. / Прожекторы: луч убивает с одного касания. Прячься в тени киоска — но киоск,"
                                " за которым стоят, скрипит, краснеет и через 3 секунды уходит под землю, так что перебегай. "
                                "Побеждает последний.",
              round_duration=ROUND, end_conditions=EndCondition.TIMER | EndCondition.REMAINING_ALIVE,
              # места по выбыванию; дожившие до 60 с делят место (SimpleModController.RoundEnded)
              placement=Placement.LAST_MAN_STANDING, min_players_alive=1,
              # удар толкает, а не убивает (как Death Carousel): урон 0, отброс в weaponHitTrigger, m_hitType 1 = Melee —
              # попадание луча (Projectile) этот триггер не трогает
              settings_overrides={"respawnEnabled": False, "useHealth": False, "showHealthBar": False,
                                  "canPunch": True, "punchDamage": 0, "punchStunsTarget": False,
                                  "weaponHitTrigger": {"m_type": 80, "m_actions": [], "m_hitType": 1}},
              player_triggers={"onDeathTrigger": [act_show_message("Попался в луч! / Caught in the light!", 1.5)],
                               "weaponHitTrigger": [
                                   act_change_velocity(PUNCH_PUSH, VelocityDir.TOWARDS_RECEIVER, Op.ADD, flags=Targets.RECEIVER),
                                   act_change_velocity(PUNCH_LIFT, VelocityDir.UP, Op.ADD, flags=Targets.RECEIVER)]})

    # --- ассеты
    def prop(fn): return mod.add_file_asset("prop", os.path.join(ASSETS, "models", fn))
    def tex(fn): return mod.add_file_asset("texture", os.path.join(ASSETS, "textures", fn))
    def wav(fn): return mod.add_file_asset("audio", os.path.join(ASSETS, "audio", fn))
    floor_obj, turret_obj, lamp_obj = prop("plaza_floor.obj"), prop("searchlight_turret.obj"), prop("searchlight.obj")
    booth_obj, barrel_obj, post_obj = prop("booth.obj"), prop("barrel.obj"), prop("lamppost.obj")
    rotor_obj, stand_obj = prop("ferris_wheel_rotor.obj"), prop("ferris_wheel_stand.obj")
    tree_obj, hill_obj, trestle_obj = prop("dead_tree.obj"), prop("hill.obj"), prop("coaster_trestle.obj")
    mascot_obj = prop("mascot_headless.obj")
    creak_wav, lamp_on_wav, hum_wav = wav("creak.wav"), wav("lamp_on.wav"), wav("lamp_hum.wav")
    concrete_mat = mod.add_material("Concrete", tex("concrete.png"), tiling=(1.0, 1.0))
    metal_mat = mod.add_material("RustMetal", tex("rust_metal.png"), tiling=(1.0, 1.0))
    booth_mat = mod.add_material("RustBooth", tex("rust_booth.png"), tiling=(2.0, 2.0))
    dirt_mat = mod.add_material("Dirt", tex("dirt.png"), tiling=(20.0, 20.0))

    # --- площадь: пол, кольцо щитов (выше лучей, твёрдые — луч и игрок упираются в них), страховка снизу
    world = mod.add(obj("World"))
    world.add(obj("Plaza", layer=LAYER_WORLD_GROUND).prop(floor_obj.guid, collision=Collision.MESH, materials=[concrete_mat.guid]))
    seg = 2 * math.pi * FENCE_R / FENCE_N + 0.05
    for k in range(FENCE_N):
        deg = 360.0 * k / FENCE_N
        a = math.radians(deg)
        h = 2.8 + (0.4 if k % 5 == 2 else 0.0) + rng.uniform(-0.1, 0.1)
        world.add(obj(f"Fence_{k}", pos=(FENCE_R * math.cos(a), h / 2, FENCE_R * math.sin(a)),
                      rot=(rng.uniform(-2, 2), tangential_yaw(deg), 0), scale=(seg, h, 0.3), layer=LAYER_WORLD_WALL)
                  .prop(PROP_CUBE, collision=Collision.BOX, materials=[booth_mat.guid if k % 3 else metal_mat.guid]))
    world.add(obj("FallVolume", pos=(0, -8, 0)).trigger(TriggerShape.BOX, size=(200, 4, 200), on_enter=[act_kill(Targets.SOURCE)]))

    # --- турель: неподвижный барабан и мачта-ориентир, над ними два вращающихся кольца голов
    turret = world.add(obj("Turret"))
    turret.add(obj("Drum", layer=LAYER_WORLD_WALL).prop(turret_obj.guid, collision=Collision.MESH, materials=[metal_mat.guid]))
    turret.add(obj("Mast", pos=(0, 6.3, 0), scale=(0.45, 9.0, 0.45))
               .prop(PROP_CUBE, collision=Collision.NONE, materials=[metal_mat.guid]))
    turret.add(obj("MastLamp", pos=(0, 10.8, 0), rot=(-35, 30, 0), scale=(2.2, 2.2, 2.2))
               .prop(lamp_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
    turret.add(obj("Beacon", pos=(0, 11.6, 0)).light((1.0, 0.15, 0.1, 1), intensity=3.0, radius=12.0, kind=LightType.POINT, spot_angle=30.0))
    turret.add(obj("BeaconBulb", pos=(0, 11.6, 0), scale=(0.35, 0.35, 0.35))
               .prop(PROP_SPHERE, collision=Collision.NONE, shadow=Shadow.OFF, tint=(1.0, 0.2, 0.1, 1)))

    def rig(rig_name, period, sign, bar_y, bar_tint):
        r = world.add(obj(rig_name).simple_animator(anim_rotate_around_axis(1.0 / period, (0, sign, 0))))
        # перекладина над барабаном показывает, куда смотрят головы этого кольца
        r.add(obj("Bar", pos=(0, bar_y, 0), scale=(0.5, 0.22, 2.9))
              .prop(PROP_CUBE, collision=Collision.NONE, tint=bar_tint, materials=[metal_mat.guid]))
        return r

    rig_a = rig("RigA", RIG_A_PERIOD, -1, TURRET_H + 0.15, (0.95, 0.8, 0.3, 1))
    rig_b = rig("RigB", RIG_B_PERIOD, 1, TURRET_H + 0.45, (0.5, 0.7, 1.0, 1))

    def head(parent, head_name, yaw, color, top, hum):
        """Голова: ось на r HEAD_R, высоте HEAD_Y; два луча-Weapon, корпус прожектора, стекло, Spot Light.
        Стартует «в небо» (−90° по X). Кольцо A — корпус сбоку барабана, B — сверху; лучи у обоих на одних высотах."""
        a = math.radians(yaw)
        h = parent.add(obj(head_name, pos=(HEAD_R * math.sin(a), HEAD_Y, HEAD_R * math.cos(a)), rot=(-90, yaw, 0)))
        # On Hit не пустой не ради искр: урон проходит, только если у триггера попадания есть хоть одно действие
        # (ModLogicTrigger.Execute); с пустым On Hit лучи в плейтесте 2026-10-26 проходили сквозь игроков без урона
        caught = [act_spawn_effect(Effect.SPARKLES, Targets.SOURCE)]
        h.add(obj("RayLow", pos=(0, -RAY_DY, 0)).weapon(beam_info(color, hum), FIRE_TIME, BLINK, on_hit=caught))
        h.add(obj("RayHigh", pos=(0, RAY_DY, 0)).weapon(beam_info(color), FIRE_TIME, BLINK, on_hit=caught))
        lamp_at = (0, 1.3, 0.3) if top else (0, 0, 0.75)
        h.add(obj("Lamp", pos=lamp_at).prop(lamp_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
        h.add(obj("Lens", pos=(lamp_at[0], lamp_at[1], lamp_at[2] + 0.64), scale=(0.66, 0.66, 0.06))
              .prop(PROP_SPHERE, collision=Collision.NONE, shadow=Shadow.OFF, tint=color))
        # свет — от стекла вдоль луча, чуть вниз; тени жёсткие, чтобы тень киоска на полу совпадала с тенью луча
        h.add(obj("Light", pos=(lamp_at[0], lamp_at[1], lamp_at[2] + 0.75), rot=(9 if top else 3, 0, 0))
              .light(color, intensity=6.0, radius=26.0, kind=LightType.SPOT, spot_angle=38.0, shadows=LightShadows.HARD))
        return h

    heads = {"A0": head(rig_a, "HeadA0", 0.0, WARM, False, hum_wav.guid),
             "A1": head(rig_a, "HeadA1", 180.0, WARM, False, None),
             "B0": head(rig_b, "HeadB0", 90.0, COLD, True, hum_wav.guid),
             "B1": head(rig_b, "HeadB1", 270.0, COLD, True, None)}

    # --- укрытия. Корень несёт коллайдер и Prop (его красит Set Color); части — дети. Рядом — зона тени (триггер)
    # и выключенный объект Rot с циклом гниения на Enable
    covers = mod.add(obj("Covers"))
    cover_objs = {}
    for cname, kind, r, deg in COVERS:
        a = math.radians(deg)
        pos = (r * math.cos(a), 0.0, r * math.sin(a))
        yaw = tangential_yaw(deg)
        tinted = []   # (объект, исходный цвет) — после подъёма цвет возвращается
        if kind == "booth":
            tint = {"Booth_Red": (1.0, 0.75, 0.7, 1), "Booth_Yellow": (1.0, 0.95, 0.6, 1),
                    "Booth_Green": (0.7, 1.0, 0.7, 1)}.get(cname, (0.7, 0.85, 1.0, 1))
            # Box по габариту модели: вместе с козырьком (стена воздуха под ним — со стороны турели, тени не отнимает).
            # Отдельный Box Collider только по корпусу plan_view и navgen не видят — сетка ботов прошла бы сквозь киоск
            root = covers.add(obj(cname, pos=pos, rot=(0, yaw, 0), scale=(1.1, 1.05, 1.0))
                              .prop(booth_obj.guid, collision=Collision.BOX, tint=tint, materials=[booth_mat.guid]))
            tinted.append((root, tint))
        elif kind == "crates":
            # штабель: нижний ящик 2.6 × 1.3 × 1.6 и верхний 1.8 × 1.2 × 1.3 — верх 2.5 м, выше обоих лучей
            low_tint, top_tint = (0.75, 0.6, 0.45, 1), (0.7, 0.55, 0.4, 1)
            root = covers.add(obj(cname, pos=(pos[0], 0.65, pos[2]), rot=(0, yaw + rng.uniform(-6, 6), 0), scale=(2.6, 1.3, 1.6))
                              .prop(PROP_CUBE, collision=Collision.BOX, tint=low_tint, materials=[metal_mat.guid]))
            # без своего поворота: поворот внутри неравномерно растянутого родителя перекосил бы ящик
            top = root.add(obj("Top", pos=(0.12, 0.96, 0.05), scale=(1.8 / 2.6, 1.2 / 1.3, 1.3 / 1.6))
                           .prop(PROP_CUBE, collision=Collision.BOX, tint=top_tint, materials=[metal_mat.guid]))
            tinted += [(root, low_tint), (top, top_tint)]
        else:
            # касса: бетонная, выше киосков и узкая — 2.2 м на r 10 дают 4.2 м² тени, 3–4 игрока вплотную
            roof_tint = (0.8, 0.25, 0.2, 1)
            root = covers.add(obj(cname, pos=(pos[0], 1.5, pos[2]), rot=(0, yaw, 0), scale=(2.2, 3.0, 2.2))
                              .prop(PROP_CUBE, collision=Collision.BOX, materials=[concrete_mat.guid]))
            roof = root.add(obj("Roof", pos=(0, 0.54, 0.08), scale=(2.6 / 2.2, 0.12, 2.6 / 2.2))
                            .prop(PROP_CUBE, collision=Collision.NONE, tint=roof_tint, materials=[metal_mat.guid]))
            root.add(obj("Window", pos=(0, 0.05, 0.51), scale=(0.6, 0.22, 0.02))
                     .prop(PROP_CUBE, collision=Collision.NONE, shadow=Shadow.OFF, tint=(1.0, 0.85, 0.4, 1)))
            tinted += [(root, (1, 1, 1, 1)), (roof, roof_tint)]
        # цикл гниения: Enable → красный и скрип → провал → лежит → подъём → исходный цвет → выключить себя.
        # Пока объект включён, повторный Set Active Enabled из зоны ничего не запускает
        rot_obj = covers.add(obj(f"{cname}_Rot", pos=pos, active=False))
        rot_obj.logic(trig_enable(
            act_set_color((1.0, 0.2, 0.12, 1.0), targets=[o.transform_guid for o, _ in tinted]),
            act_play_sound(creak_wav.guid, 1.0, Targets.RECEIVER),
            act_wait(ROT_WARN),
            act_spawn_effect(Effect.WOOD, Targets.RECEIVER),
            act_play_tween([root.transform_guid], Tween.LOCAL_POSITION, end=(0, -ROT_DEPTH, 0), seconds=ROT_SINK, ease=Ease.EASE_IN_QUAD),
            act_wait(ROT_SINK + ROT_DOWN),
            act_play_tween([root.transform_guid], Tween.LOCAL_POSITION, end=(0, ROT_DEPTH, 0), seconds=ROT_RISE, ease=Ease.EASE_OUT_QUAD),
            act_wait(ROT_RISE),
            *[act_set_color(c, targets=[o.transform_guid]) for o, c in tinted],
            act_set_active(ActiveState.DISABLED, [rot_obj.transform_guid])))
        # зона тени: от задней стенки до забора, шириной как тень посередине зоны. On Stay, а не On Enter: кто стоял
        # в зоне, пока укрытие лежало, после подъёма не «входит» заново — On Enter дал бы ему сидеть там вечно
        r0 = r + BACK[kind]
        depth, mid = FENCE_IN - r0, (FENCE_IN + r0) / 2
        width = WIDTH[kind] * mid / r + 0.4
        covers.add(obj(f"{cname}_Shadow", pos=(mid * math.cos(a), 1.1, mid * math.sin(a)), rot=(0, yaw, 0)).trigger(
            TriggerShape.BOX, size=(width, 2.2, depth), stay_interval=ROT_TICK,
            on_stay=[act_set_active(ActiveState.ENABLED, [rot_obj.transform_guid])]))
        cover_objs[cname] = (root, r, deg)

    # --- мелочь: бочки и хлам у забора за укрытиями (без коллизии — не отнимают места в тени), безголовые маскоты
    decor = mod.add(obj("Decor"))
    for i, (cname, _, r, deg) in enumerate(COVERS):
        for j in range(2):
            d = math.radians(deg + rng.choice((-1, 1)) * rng.uniform(9, 16))
            rr = 12.7 + rng.uniform(-0.2, 0.2)
            decor.add(obj(f"Barrel_{i}_{j}", pos=(rr * math.cos(d), 0, rr * math.sin(d)),
                          rot=(0, rng.uniform(0, 360), rng.choice((0, 0, 90))))
                      .prop(barrel_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
    for i, deg in enumerate((87.5, 267.5)):   # между укрытиями, у забора
        a = math.radians(deg)
        decor.add(obj(f"Mascot_{i}", pos=(12.6 * math.cos(a), 0, 12.6 * math.sin(a)), rot=(0, tangential_yaw(deg) + 90, 8))
                  .prop(mascot_obj.guid, collision=Collision.NONE, tint=(0.9, 0.55, 0.75, 1)))

    # --- задний план: фонари за забором (тусклый тёплый свет, чтобы в тени было видно), колесо, горки, холмы
    backdrop = mod.add(obj("Backdrop"))
    backdrop.add(obj("OuterGround", pos=(0, -0.05, 0), scale=(18, 1, 18)).prop(PROP_PLANE, collision=Collision.NONE, materials=[dirt_mat.guid]))
    for i in range(8):
        deg = 22.5 + 45 * i
        a = math.radians(deg)
        p = backdrop.add(obj(f"Lamppost_{i}", pos=(15.2 * math.cos(a), 0, 15.2 * math.sin(a)),
                             rot=(0, 180 - deg, rng.uniform(-5, 5) if i in (2, 5) else 0))
                         .prop(post_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
        if i % 2 == 0:   # горит каждый второй — заброшенный парк
            p.add(obj("Glow", pos=(0.9, 4.5, 0)).light((1.0, 0.75, 0.45, 1), intensity=1.4, radius=10.0, kind=LightType.POINT, spot_angle=30.0))
    wheel = backdrop.add(obj("FerrisWheel", pos=(-6, 7.1, 34)).prop(stand_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
    wheel.add(obj("Rotor").prop(rotor_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid])
              .mover(MoverDir.CUSTOM, (0, 0, 0), 0.0, MoverAxis.Z, (0, 0, 1), 8.0))
    for i in range(5):
        backdrop.add(obj(f"Trestle_{i}", pos=(26 + 5 * i, 0, -16 + 6.5 * i), rot=(0, 35 + rng.uniform(-8, 8), rng.uniform(-6, 6)))
                     .prop(trestle_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
    for i in range(12):
        a = 2 * math.pi * i / 12 + rng.uniform(-0.1, 0.1)
        r, s = rng.uniform(58, 72), rng.uniform(0.8, 1.5)
        backdrop.add(obj(f"Hill_{i}", pos=(r * math.cos(a), -0.6, r * math.sin(a)), rot=(0, rng.uniform(0, 360), 0),
                         scale=(s, s * rng.uniform(0.8, 1.3), s)).prop(hill_obj.guid, collision=Collision.NONE, materials=[dirt_mat.guid]))
    for i in range(14):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(20, 40)
        backdrop.add(obj(f"DeadTree_{i}", pos=(r * math.cos(a), 0, r * math.sin(a)), rot=(0, rng.uniform(0, 360), rng.uniform(-6, 6)),
                         scale=(rng.uniform(0.8, 1.4),) * 3).prop(tree_obj.guid, collision=Collision.NONE, tint=(0.35, 0.28, 0.2, 1)))

    # --- спавн: общий круг вокруг турели (валидатору хватает одного общего спавна)
    mod.add(obj("Player Spawnpoints")).add(
        obj("Spawn_Ring", pos=(0, 1.0, 0)).player_spawn(SpawnShape.CIRCLE, SpawnUsage.INITIAL, radius=SPAWN_R, shared=True))

    # --- расписание: Round Start → Wait → опустить голову (твин вокруг локальной X на +90°) + щелчок и сообщение
    def lower(key, message):
        return [act_play_tween([heads[key].transform_guid], Tween.ROTATE_LOCAL_AXIS, axis=(1, 0, 0), degrees=90.0,
                               seconds=RAISE_TIME, ease=Ease.EASE_OUT_QUAD),
                act_play_sound(lamp_on_wav.guid, 1.0, Targets.RECEIVER),
                act_show_message(message, 2.0)]

    mod.add(obj("Director").logic(trig_round_start(
        act_show_message("Прячься в тени — но укрытие гниёт и проваливается через 3 с! / Hide in the shadows — but cover rots away in 3 s!", 3.5),
        act_wait(T_A0),
        *lower("A0", "Прожектор! / Searchlight!"),
        act_wait(T_A1 - T_A0),
        *lower("A1", "Второй прожектор! / Second searchlight!"),
        act_wait(T_B0 - T_A1),
        *lower("B0", "Встречный прожектор! / Counter-light!"),
        act_wait(T_B1 - T_B0),
        *lower("B1", "Все прожекторы! / All lights on!"))))
    mod.add(obj("Notes").note("Сгенерировано build_mod.py из packs/abandoned-park/minigames/searchlights/DESIGN.md"))
    new_lighting = not os.path.isfile(os.path.join(os.path.expandvars(workshop), name, "Data", "Lighting.json"))
    out = mod.write(workshop)

    # --- превью для окна Load a saved mod: план сверху по первому проходу
    os.makedirs(os.path.join(HERE, "plan"), exist_ok=True)
    mod.preview_image = os.path.join(HERE, "plan", "preview.png")
    plan_view.render_preview(out, mod.preview_image)

    # --- сетка ботов: боты идут к узлу Is AI Goal в тени кассы и стоят там; по прямой упёрлись бы в саму кассу
    root, r, deg = cover_objs[COVER_BOTS]
    a = math.radians(deg)
    goal = (12.3 * math.cos(a), 0.5, 12.3 * math.sin(a))
    # шаг 3 м, а не 3.5: при 3.5 решётка не доходит до полосы у забора, и цель держалась на одной связи
    nodes, edges, warnings = navgen.generate(out, [{"name": "Nav_Goal", "pos": goal, "kind": "ground"}], spacing=3.0)
    nav = mod.add(obj("AI Navigation"))
    node_objs = [nav.add(obj(n, pos=p).ai_node(is_goal=(n == "Nav_Goal"))) for n, p in nodes]
    link_ai_nodes(node_objs, edges)
    for w in warnings:
        print("сетка ботов:", w)
    print(f"сетка ботов: {len(nodes)} узлов, {len(edges)} связей")
    return style_project(mod.write(workshop), "Searchlights", replace_lighting=new_lighting)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    out = build(sys.argv[1] if len(sys.argv) > 1 else "Searchlights", sys.argv[2] if len(sys.argv) > 2 else WORKSHOP)
    print("written:", out)
