"""Собирает мод Death Carousel по DESIGN.md в папку WorkshopMods редактора.

Запуск из корня репозитория:  python packs/abandoned-park/minigames/death-carousel/build_mod.py [имя мода] [папка WorkshopMods]
По умолчанию пишет «Death Carousel» в WorkshopMods редактора. Сцену, настройки и ассеты пересобирает целиком; превью
(Data/Preview.jpg после сохранения в редакторе), Preview Image мини-игры и данные Workshop сохраняет (pmgen.Mod.write).
"""
import math
import os
import random
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "pummel-party-level-design", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "packs", "abandoned-park", "assets", "art-direction"))
from core_style import style_project
from pmgen import *  # noqa: E402,F403
import plan_view  # noqa: E402

ASSETS = os.path.join(ROOT, "packs", "abandoned-park", "assets")
WORKSHOP = r"%USERPROFILE%\AppData\LocalLow\Rebuilt Games\Pummel Party\WorkshopMods"
HERE = os.path.dirname(os.path.abspath(__file__))

DECK_Y = 2.0          # верх пола карусели над водой
DECK_R = 10.0         # внешний радиус карусели (край из секторов carousel_sector.obj)
# разгон: до SPIN_START карусель стоит (игроков ставят на точки появления, пока всё неподвижно), потом каждые
# SPIN_STEP секунд берёт следующую скорость из списка, град/с; последняя держится до конца раунда.
# 45 град/с — край r 7 едет 5.5 м/с при беге 6 м/с
SPIN_START = 1.5
SPIN_STEP = 4.0
SPIN_RAMP = (15.0, 22.0, 30.0, 37.0, 45.0)
# метёлки разгоняются так же, с момента включения: две пары в разные стороны и с разным шагом, чтобы в такт
# не напрыгаться; относительно пола их скорость меняется ещё и вместе с каруселью
SWEEP_A_RAMP = (-30.0, -38.0, -46.0, -54.0, -62.0, -70.0)
SWEEP_C_RAMP = (50.0, 60.0, 70.0, 80.0, 90.0)
SWEEP_PUSH, SWEEP_LIFT = 8.0, 5.0   # м/с от метлы: толкает чуть сильнее удара (7 и 4.5), но добавляет, а не задаёт скорость
SWEEP_FROM = 0.55     # брусья начинаются у колонны (половина её ширины 0.5), чтобы у оси не было безопасного кольца
# у колонны толчок сильнее (разбор 2026-10-25): при одинаковой скорости 8 м/с метла уносила на 3.2 м, и от колонны
# до края диска r 7 было не долететь — центр был безопасен. 12 м/с за те же 0.4 с полёта — 4.8 м: с r 0.6–3.5
# приземляешься на r 5.4–8.3, у края или уже за ним. Последствие удара метлой одинаково по всей длине бруса
SWEEP_SPLIT, SWEEP_PUSH_IN = 3.5, 12.0
# зона толчка по размеру бруса (0.35 × 0.55 м): прежняя 0.9 × 1.4 м ловила игрока, уже перепрыгнувшего брус (прыжок 0.98 м)
SWEEP_ZONE_W, SWEEP_ZONE_H = 0.4, 0.6
# колонна под током с фазы невесомости: каждые SHOCK_EVERY с отталкивает всех в радиусе SHOCK_R от оси. При
# гравитации ×0.5 полёт 0.48 с, отлёт 3.4 м — с r 1.2 на r 4.6, под метлы. Стоять у колонны в финале нельзя
SHOCK_R, SHOCK_EVERY, SHOCK_PUSH, SHOCK_LIFT = 1.9, 1.5, 7.0, 3.0
HORSE_R = 6.5         # кольцо шестов с лошадками
HORSE_LOW = -0.25     # нижняя точка лошадки: седло на 0.8 м над полом — запрыгнуть можно (прыжок 0.98 м)
HORSE_RISE = 0.9      # ход вверх; на подъёме седло 1.7 м — брусья (0.55 м) проходят под стоящим на нём
ROOF_H = 6.0          # высота крыши над полом: камера третьего лица у края смотрит под неё
# фазы эскалации, с от начала раунда (прожарка 2026-10-25: расписание 90-секундного раунда, сжатое в 0.7 раза;
# бэклог 2026-10-27: ещё ×0.8 — с двумя жизнями выбывают позже, а раунд те же 60 с)
SCHEDULE_K = 0.8
EDGE_FALL = (18.0 * SCHEDULE_K, 49.0 * SCHEDULE_K)   # когда падает каждый из 8 секторов края, с (у каждого своя случайная задержка)
EDGE_WARN = 1.5       # красный сектор и скрип до падения
T_SWEEP_A, T_EDGE, T_SWEEP_C, T_GRAVITY = (t * SCHEDULE_K for t in (7.0, 18.0, 28.0, 42.0))
# две жизни (бэклог 2026-10-27): первый вылетевший смотрел 50 с. Кислота отнимает жизнь и возвращает на карусель
# (Change Health −1 → при 0 HP игрок умирает сам, SimpleModPlayer.ChangeHealth → KillPlayer), без респауна.
# Last Man Standing остаётся: выбывает тот, у кого кончились жизни
LIVES = 2
RETURN_POINT = (0.0, 3.5)   # x, z точки возврата на внутреннем диске (мир); пол под ней вращается
RING_C = True               # вторая метла; снять, если на плейтесте первый вылетает раньше 15 с
# лошадки ломаются после невесомости, иначе двое на сёдлах пережидают финал. Перед этим HORSE_WARN с краснеют и
# скрипят. Шесты остаются: на них держится крыша
HORSE_BREAK_AFTER, HORSE_WARN = 6.0, 1.5
PUNCH_PUSH, PUNCH_LIFT = 7.0, 4.5   # м/с от удара: в полёте ~0.36 с при гравитации 25 — отлёт на 2–3 м
# обломки сыплются с конструкции крыши: появляются прямо под ней (низ крыши — ROOF_H), а не над, иначе пролетали
# бы сквозь твёрдую крышу (Mover коллизий не замечает)
# фаза обломков (выключена 2026-10-25: случайный стан без метки на полу — смерть, которую не прочитать) убрана из
# сборщика 2026-11-25 при переходе на два раунда; прежний код — в истории git
POND_HALF = 30.0      # пруд 60 × 60 м вокруг карусели
GRAVITY = 9.81        # Physics.gravity по умолчанию; гравитация игрока = playerGravity · g_новая / 9.81 (SimpleModPlayer)
ROUND = 60.0          # Round Duration: вылетевший первым не смотрит полторы минуты
ROUNDS = 2            # ревью 2026-11-22: выбывший в первом раунде играет снова; у каждого раунда своя копия карусели


def spin_chain(target_guid, ramp, duration):
    """Вращение с разгоном: Mover нельзя включить позже или ускорить, поэтому это цепочка твинов «повернуть на угол
    за SPIN_STEP секунд» (RotateAroundWorldAxis вокруг Y, линейно) с Wait той же длины; скорости по очереди из ramp,
    последняя держится, пока не наберётся duration."""
    actions, speeds = [], list(ramp)
    for _ in range(math.ceil(duration / SPIN_STEP)):
        speed = speeds.pop(0) if len(speeds) > 1 else speeds[0]
        actions += [act_play_tween([target_guid], Tween.ROTATE_WORLD_AXIS, axis=(0, 1, 0), degrees=speed * SPIN_STEP,
                                   seconds=SPIN_STEP, ease=Ease.LINEAR),
                    act_wait(SPIN_STEP)]
    return actions


def build(name: str, workshop: str = WORKSHOP) -> str:
    rng = random.Random("death-carousel")
    mod = Mod(name, description="Rusted Park: stay on the spinning carousel above the acid pond and push the others off. Two "
                                "rounds, two lives in each: your first fall puts you back on the disc. Last one standing "
                                "wins. / Карусель смерти: держись на карусели над кислотным прудом и сталкивай остальных. Два"
                                " раунда, в каждом две жизни: после первого падения вернёшься на диск. Побеждает последний.",
              rounds=ROUNDS, round_duration=ROUND, end_conditions=EndCondition.TIMER | EndCondition.REMAINING_ALIVE,
              # места по выбыванию. Last Man Standing по коду — тоже очки: умерший k-м получает 10·k
              # (SimpleModPlayer, при смерти), дожившие до таймера — 10·(выбывших + 1) (SimpleModController.RoundEnded).
              # Прежние «+1 в секунду и −3 за удар» отменены (прожарка 2026-10-25): раунд кончается сразу после падения
              # предпоследнего, поэтому у двух последних секунд поровну, и места решали удары — чаще всего ботов
              placement=Placement.LAST_MAN_STANDING, min_players_alive=1,
              # удар не убивает, а отталкивает. Без здоровья у игрока 1 HP (SimpleModPlayer.MaxHealth), и удар с уроном 1
              # убивал сразу; урон 0 даёт только анимацию вздрагивания. Своего отброса у удара нет — он в weaponHitTrigger:
              # Source — бьющий, Receiver — получивший, Towards Receiver = от бьющего. m_hitType 1 = Melee; при 0 триггер
              # не срабатывает ни на что. Оглушение выключено: длительность приводится к целым секундам, 0.8 → 0
              # здоровье включено только ради жизней (LIVES): удар с уроном 0 по-прежнему лишь вздрагивание
              settings_overrides={"respawnEnabled": False, "useHealth": True, "health": LIVES, "showHealthBar": True,
                                  "canPunch": True, "punchDamage": 0, "punchStunsTarget": False,
                                  "weaponHitTrigger": {"m_type": 80, "m_actions": [], "m_hitType": 1}},
              player_triggers={"onDeathTrigger": [act_show_message("Минус один! / One down!", 1.5)],
                               "weaponHitTrigger": [
                                   act_change_velocity(PUNCH_PUSH, VelocityDir.TOWARDS_RECEIVER, Op.ADD, flags=Targets.RECEIVER),
                                   act_change_velocity(PUNCH_LIFT, VelocityDir.UP, Op.ADD, flags=Targets.RECEIVER)]})

    # --- ассеты
    def prop(fn): return mod.add_file_asset("prop", os.path.join(ASSETS, "models", fn))
    def tex(fn): return mod.add_file_asset("texture", os.path.join(ASSETS, "textures", fn))
    def wav(fn): return mod.add_file_asset("audio", os.path.join(ASSETS, "audio", fn))
    deck_obj, roof_obj, debris_obj = prop("carousel_deck.obj"), prop("carousel_roof.obj"), prop("debris.obj")
    sector_obj, zone_obj = prop("carousel_sector.obj"), prop("crown_zone.obj")
    creak_wav = wav("creak.wav")
    horse_obj, headless_obj = prop("horse.obj"), prop("horse_headless.obj")
    # колесо из двух моделей: крутится только ротор, опоры стоят (pivot у обеих в ступице)
    rotor_obj, stand_obj = prop("ferris_wheel_rotor.obj"), prop("ferris_wheel_stand.obj")
    lamp_obj, barrel_obj, booth_obj = prop("lamppost.obj"), prop("barrel.obj"), prop("booth.obj")
    tree_obj, hill_obj = prop("dead_tree.obj"), prop("hill.obj")
    sweep_wav = wav("sweep.wav")
    mod.music_guid = wav("carousel_music.wav").guid
    paint_mat = mod.add_material("CarouselPaint", tex("carousel_paint.png"), tiling=(1.0, 1.0))
    metal_mat = mod.add_material("RustMetal", tex("rust_metal.png"), tiling=(1.0, 1.0))
    rust_mat = mod.add_material("RustBooth", tex("rust_booth.png"), tiling=(2.0, 2.0))
    dirt_mat = mod.add_material("Dirt", tex("dirt.png"), tiling=(20.0, 20.0))

    # --- пруд и зона смерти: всё ниже пола карусели
    world = mod.add(obj("World"))
    # сетка воды центрирована на позиции объекта (LowPolyWater: Width × CellSize метров)
    world.add(obj("Pond").water(
        width=30, height=30, cell=2.0, deep=(0.12, 0.45, 0.08, 0.8), shallow=(0.45, 1.0, 0.2, 0.8), froth=(0.8, 1.0, 0.6, 1)))
    # кислота: взрыв на месте падения, перенос на диск (Match Transform → TeleportPlayer, как чекпоинты Coaster Run),
    # потом минус жизнь. Порядок важен: с последней жизнью игрок умирает уже на карусели, а не под водой
    return_point = world.add(obj("ReturnPoint", pos=(RETURN_POINT[0], DECK_Y + 1.2, RETURN_POINT[1])))
    world.add(obj("KillVolume", pos=(0, -0.6, 0)).trigger(
        TriggerShape.BOX, size=(2 * POND_HALF + 4, 1.6, 2 * POND_HALF + 4),
        on_enter=[act_spawn_effect(Effect.EXPLOSION, Targets.SOURCE),
                  act_show_message("Минус жизнь! / Lost a life!", 1.5, MsgTarget.TARGET, Targets.SOURCE),
                  act_match_transform(return_point.transform_guid, values=1 | 2 | 4 | 16, flags=Targets.SOURCE),
                  act_change_health(1, Op.SUB, Targets.SOURCE)]))
    world.add(obj("Axle", pos=(0, DECK_Y / 2 - 0.25, 0), scale=(1.4, DECK_Y + 0.5, 1.4), layer=LAYER_WORLD_WALL)
              .prop(PROP_CUBE, collision=Collision.BOX, materials=[metal_mat.guid]))

    # --- два раунда (ревью 2026-11-22). Сцена между раундами не перезагружается, а цепочки Wait не обрываются ни
    # сменой раунда, ни выключением объекта (ModActionRunner — корутина GameManager): раунд на выбывание обычно кончается
    # раньше 60 с, и расписание первого раунда доигрывало бы во втором. Поэтому всё, что меняется за раунд, собрано в
    # копию Round_k, своя на каждый раунд: карусель, сектора края, метлы, колонна под током, фазы режиссёра. Round End
    # первой копии выключает её и включает вторую. Старые цепочки дальше только включают объекты под выключенным
    # родителем: activeInHierarchy остаётся false, Enable у них не срабатывает, поэтому всё глобальное (сообщения,
    # звук, гравитация) висит на Enable объектов-фаз внутри копии, а не прямо в цепочке режиссёра
    length, mid = DECK_R - SWEEP_FROM, (DECK_R + SWEEP_FROM) / 2

    def build_round(k):
        root = world.add(obj(f"Round_{k}", active=(k == 1)))
        # --- карусель: всё дочернее вращается вместе с родителем. Стоящего игрока везёт CharacterMover.DoPlatformMovement
        carousel = root.add(obj("Carousel", pos=(0, DECK_Y, 0)))
        carousel.add(obj("Deck", layer=LAYER_WORLD_GROUND)
                     .prop(deck_obj.guid, collision=Collision.MESH, materials=[paint_mat.guid]))
        # край r 7…10 — 8 секторов; каждый в свой случайный момент краснеет, скрипит и уходит вниз в пруд вместе с теми,
        # кто на нём стоит. Задержки разные: у каждого события Round Start свой сид (ModEvent.Seed), общий для всех
        # игроков. Цвет, скрип и падение — на Enable дочернего Fall, чтобы опоздавшая цепочка прошлого раунда молчала
        for j in range(8):
            sector = carousel.add(obj(f"Edge_{j}", rot=(0, 45 * j, 0), layer=LAYER_WORLD_GROUND)
                                  .prop(sector_obj.guid, collision=Collision.MESH, materials=[paint_mat.guid]))
            fall = sector.add(obj("Fall", pos=(8.5, 0.5, 0), active=False).logic(trig_enable(   # точка звука — середина
                act_set_color((1.0, 0.25, 0.15, 1.0), targets=[sector.transform_guid]),
                act_play_sound(creak_wav.guid, 1.0, Targets.RECEIVER),
                act_wait(EDGE_WARN),
                act_play_tween([sector.transform_guid], Tween.LOCAL_POSITION, end=(0, -8, 0), seconds=1.0,
                               ease=Ease.EASE_IN_QUAD),
                act_set_active(ActiveState.DISABLED, [sector.transform_guid]))))
            sector.add(obj("Crumble", pos=(8.5, 0.5, 0)).logic(trig_round_start(
                act_wait(*EDGE_FALL),
                act_set_active(ActiveState.ENABLED, [fall.transform_guid]))))
        column = carousel.add(obj("Column", pos=(0, ROOF_H / 2, 0), scale=(1.0, ROOF_H, 1.0), layer=LAYER_WORLD_WALL)
                              .prop(PROP_CUBE, collision=Collision.BOX, materials=[metal_mat.guid]))
        # колонна под током (финал): неподвижный триггер на оси, выключен до T_GRAVITY. On Stay с интервалом даёт толчок
        # каждому, кто внутри, в кадре срабатывания. Объект стоит на оси, поэтому Towards Source — от колонны наружу
        shock = root.add(obj("ColumnShock", pos=(0, DECK_Y, 0), active=False).trigger(
            TriggerShape.CAPSULE, radius=SHOCK_R, height=3.0, center=(0, 1.2, 0), stay_interval=SHOCK_EVERY,
            on_stay=[act_change_velocity(SHOCK_PUSH, VelocityDir.TOWARDS_SOURCE, Op.ADD),
                     act_change_velocity(SHOCK_LIFT, VelocityDir.UP, Op.ADD),
                     act_play_sound(sweep_wav.guid, 0.7, Targets.RECEIVER)]))
        ring_k = SHOCK_R / 2.4   # crown_zone.obj — кольцо r 2.25…2.5 под r 2.4
        shock.add(obj("Ring", pos=(0, 0.03, 0), scale=(ring_k, 1, ring_k))
                  .prop(zone_obj.guid, collision=Collision.NONE, shadow=Shadow.OFF, tint=(1.0, 0.15, 0.1, 1)))
        # крыша твёрдая по форме конуса (Mesh): Box по габариту сделал бы плоский потолок и плоский верх
        carousel.add(obj("Roof", pos=(0, ROOF_H, 0), scale=(0.9, 0.7, 0.9), layer=LAYER_WORLD_WALL)
                     .prop(roof_obj.guid, collision=Collision.MESH, materials=[paint_mat.guid]))
        horses = []
        for i in range(8):
            # между лучами кольцевого спавна (0°, 45°, …) и вне его радиуса, чтобы никто не появился в лошадке
            a = math.radians(22.5 + 45 * i)
            x, z = HORSE_R * math.cos(a), HORSE_R * math.sin(a)
            carousel.add(obj(f"Pole_{i}", pos=(x, ROOF_H / 2, z), scale=(0.18, ROOF_H, 0.18), layer=LAYER_WORLD_WALL)
                         .prop(PROP_CUBE, collision=Collision.BOX, materials=[metal_mat.guid]))
            # лошадка ходит вверх-вниз по шесту; твёрдое только седло (Box Collider по верху туловища)
            model = headless_obj if i == 5 else horse_obj
            horses.append(carousel.add(obj(f"Horse_{i}", pos=(x, HORSE_LOW, z), rot=(0, -math.degrees(a), 0),
                                           layer=LAYER_WORLD_WALL)
                         .prop(model.guid, collision=Collision.NONE, materials=[paint_mat.guid])
                         .box_collider(center=(0, 0.95, 0), size=(0.6, 0.2, 1.3))
                         .simple_animator(anim_move_along_line(0.4, (0, HORSE_RISE, 0)), time_offset=0.3 * i)))

        # --- метёлки. Низкие брусья (верх 0.55 м) перепрыгиваются. Брус без коллизии, толчок даёт триггер:
        # объект Sweeper_* стоит в центре, значит Towards Source направлено от оси наружу
        def sweeper_ring(name, ramp, enabled_at, angles, tint):
            ring = root.add(obj(name, pos=(0, DECK_Y, 0), active=False))
            # Enable срабатывает, когда фаза включает кольцо: с этого момента оно разгоняется
            ring.logic(trig_enable(*spin_chain(ring.transform_guid, ramp, ROUND - enabled_at)))
            for n, deg in enumerate(angles):
                # брус — один объект, триггеров два: у колонны (до SWEEP_SPLIT) толчок сильнее, дальше — обычный
                arm = ring.add(obj(f"Sweeper_{n}", rot=(0, deg, 0)))
                for part, z0, z1, push in (("Inner", SWEEP_FROM, SWEEP_SPLIT, SWEEP_PUSH_IN),
                                           ("Outer", SWEEP_SPLIT, DECK_R, SWEEP_PUSH)):
                    arm.add(obj(part).trigger(
                        TriggerShape.BOX, size=(SWEEP_ZONE_W, SWEEP_ZONE_H, z1 - z0),
                        center=(0, SWEEP_ZONE_H / 2, (z0 + z1) / 2),
                        on_enter=[act_change_velocity(push, VelocityDir.TOWARDS_SOURCE, Op.ADD),
                                  act_change_velocity(SWEEP_LIFT, VelocityDir.UP, Op.ADD),
                                  act_play_sound(sweep_wav.guid, 0.9, Targets.RECEIVER)]))
                arm.add(obj("Bar", pos=(0, 0.35, mid), scale=(0.35, 0.4, length))
                        .prop(PROP_CUBE, collision=Collision.NONE, tint=tint))
            return ring

        ring_a = sweeper_ring("RingA", SWEEP_A_RAMP, T_SWEEP_A, (0, 180), (0.95, 0.8, 0.15, 1))
        ring_c = sweeper_ring("RingC", SWEEP_C_RAMP, T_SWEEP_C, (90, 270), (0.85, 0.2, 0.15, 1)) if RING_C else None

        # --- низкие препятствия на внутреннем диске (ниже прыжка): упавшая лошадка и ящики между лучами спавна
        for name, r, deg, y, rot, scale, prop_guid, mat in (
                # лежащая на боку лошадка: ширина туловища 0.45 м становится высотой
                ("FallenHorse", 2.0, 22.5, 0.23, (0, 30, 90), (1, 1, 1), horse_obj.guid, paint_mat),
                ("Crate_0", 2.4, 157.5, 0.25, (0, 20, 0), (0.6, 0.5, 1.4), PROP_CUBE, rust_mat),
                ("Crate_1", 2.3, 292.5, 0.23, (0, -35, 0), (1.2, 0.45, 0.6), PROP_CUBE, rust_mat)):
            a = math.radians(deg)
            carousel.add(obj(name, pos=(r * math.cos(a), y, r * math.sin(a)), rot=rot, scale=scale, layer=LAYER_WORLD_WALL)
                         .prop(prop_guid, collision=Collision.BOX, materials=[mat.guid]))

        # --- разгон карусели: до SPIN_START стоит, дальше spin_chain. Опоздавшие твины крутят уже выключенную копию
        root.add(obj("Spinner").logic(trig_round_start(
            act_wait(SPIN_START), *spin_chain(carousel.transform_guid, SPIN_RAMP, ROUND - SPIN_START))))

        # --- фазы: всё глобальное — на Enable; режиссёр только ждёт и включает фазы
        phases = root.add(obj("Phases"))

        def phase(pname, *actions):
            return phases.add(obj(pname, active=False).logic(trig_enable(*actions)))

        p_sweep_a = phase("SweepA", act_show_message("Метла! / Sweepers!", 2.0),
                          act_set_active(ActiveState.ENABLED, [ring_a.transform_guid]))
        p_edge = phase("Edge", act_show_message("Край осыпается! / The edge is crumbling!", 2.0))   # сектора падают сами
        p_sweep_c = phase("SweepC", act_show_message("Ещё метла! / More sweepers!", 2.0),
                          act_set_active(ActiveState.ENABLED, [ring_c.transform_guid])) if RING_C else None
        # низкая гравитация вдвое удлиняет полёт от удара (0.36 → 0.72 с, отлёт ~2.5 → ~5 м): на диске r 7 почти
        # любой удар становится смертельным — это финальная фаза, после неё раунд обычно кончается за секунды
        p_final = phase("Final", act_set_gravity((0, -GRAVITY / 2, 0)),
                        act_show_message("Невесомость! Колонна под током! / Low gravity! The pole is live!", 2.5),
                        act_set_color((1.0, 0.2, 0.1, 1.0), targets=[column.transform_guid]),
                        act_set_active(ActiveState.ENABLED, [shock.transform_guid]))
        # поломка — на Enable фазы, как у остальных. Лошадок выключаем, а не опускаем: их позицию каждый кадр задаёт Simple Animator
        horse_ids = [h.transform_guid for h in horses]
        p_horses = phase("HorsesBreak",
                         act_set_color((1.0, 0.25, 0.15, 1.0), targets=horse_ids),
                         act_play_sound(creak_wav.guid, 1.0, Targets.RECEIVER),
                         act_show_message("Лошадки трещат! / The horses are cracking!", 1.5),
                         act_wait(HORSE_WARN),
                         *[act_spawn_effect(Effect.WOOD, Targets.ADVANCED, [g]) for g in horse_ids],
                         act_set_active(ActiveState.DISABLED, horse_ids))
        # глобальную гравитацию игра возвращает только после мини-игры (SimpleModController.OnDestroy), между раундами
        # нет: второй раунд сам начинается с обычной
        start = ([act_set_gravity((0, -GRAVITY, 0)),
                  act_show_message("Раунд 2: новая карусель! Держись! / Round 2: a fresh carousel! Hold on!", 2.5)]
                 if k > 1 else [act_show_message("Держись! / Hold on!", 2.0)])
        root.add(obj("Director").logic(trig_round_start(
            *start,
            act_wait(T_SWEEP_A),
            act_set_active(ActiveState.ENABLED, [p_sweep_a.transform_guid]),
            act_wait(T_EDGE - T_SWEEP_A),
            act_set_active(ActiveState.ENABLED, [p_edge.transform_guid]),
            act_wait(T_SWEEP_C - T_EDGE),
            *([act_set_active(ActiveState.ENABLED, [p_sweep_c.transform_guid])] if RING_C else []),
            act_wait(T_GRAVITY - T_SWEEP_C),
            act_set_active(ActiveState.ENABLED, [p_final.transform_guid]),
            act_wait(HORSE_BREAK_AFTER),
            act_set_active(ActiveState.ENABLED, [p_horses.transform_guid]))))
        return root

    rounds = [build_round(k) for k in range(1, ROUNDS + 1)]
    # смена копий: Round End включённой копии выключает её и включает следующую. Подписка на события раунда — в
    # OnEnable (RoundStartTrigger), поэтому выключенная копия их не получает, а включённая получит Round Start нового раунда
    for cur, nxt in zip(rounds, rounds[1:]):
        cur.add(obj("NextRound").logic(trig_round_end(
            act_set_active(ActiveState.DISABLED, [cur.transform_guid]),
            act_set_active(ActiveState.ENABLED, [nxt.transform_guid]))))

    # --- задний план: берег ниже воды, фонари по кромке, мусор в пруду, колесо обозрения, холмы и деревья
    backdrop = mod.add(obj("Backdrop"))
    backdrop.add(obj("OuterGround", pos=(0, -0.4, 0), scale=(18, 1, 18))
                 .prop(PROP_PLANE, collision=Collision.NONE, materials=[dirt_mat.guid]))
    backdrop.add(obj("FallVolume", pos=(0, -8, 0)).trigger(TriggerShape.BOX, size=(400, 4, 400),
                                                           on_enter=[act_kill(Targets.SOURCE)]))
    for i in range(8):
        a = 2 * math.pi * i / 8
        tilt = (0, -math.degrees(a), 0) if i not in (1, 6) else (9, -math.degrees(a), -7)
        backdrop.add(obj(f"Lamppost_{i}", pos=((POND_HALF + 2) * math.cos(a), -0.4, (POND_HALF + 2) * math.sin(a)), rot=tilt)
                     .prop(lamp_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
    # мусор в воде без коллизии: иначе сбитый игрок приземлится на бочку выше зоны смерти
    for i in range(7):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(14, 26)
        backdrop.add(obj(f"FloatingBarrel_{i}", pos=(r * math.cos(a), -0.45, r * math.sin(a)),
                         rot=(rng.uniform(60, 100), rng.uniform(0, 360), 0))
                     .prop(barrel_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
    backdrop.add(obj("SunkenBooth", pos=(-19, -0.9, 15), rot=(0, 35, 14))
                 .prop(booth_obj.guid, collision=Collision.NONE, materials=[rust_mat.guid]))
    wheel = backdrop.add(obj("FerrisWheel", pos=(0, 7.1, -POND_HALF - 14))
                         .prop(stand_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid]))
    wheel.add(obj("Rotor").prop(rotor_obj.guid, collision=Collision.NONE, materials=[metal_mat.guid])
              .mover(MoverDir.CUSTOM, (0, 0, 0), 0.0, MoverAxis.Z, (0, 0, 1), 10.0))
    for i in range(12):
        a = 2 * math.pi * i / 12 + rng.uniform(-0.1, 0.1)
        r, s = rng.uniform(60, 74), rng.uniform(0.8, 1.6)
        backdrop.add(obj(f"Hill_{i}", pos=(r * math.cos(a), -0.6, r * math.sin(a)), rot=(0, rng.uniform(0, 360), 0),
                         scale=(s, s * rng.uniform(0.8, 1.4), s)).prop(hill_obj.guid, collision=Collision.NONE, materials=[dirt_mat.guid]))
    for i in range(16):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(35, 52)
        backdrop.add(obj(f"DeadTree_{i}", pos=(r * math.cos(a), -0.5, r * math.sin(a)), rot=(0, rng.uniform(0, 360), rng.uniform(-6, 6)),
                         scale=(rng.uniform(0.8, 1.4),) * 3).prop(tree_obj.guid, collision=Collision.NONE, tint=(0.35, 0.28, 0.2, 1)))

    # --- спавн: общий круг r 4 внутри кольца лошадок (валидатору хватает одного общего спавна)
    mod.add(obj("Player Spawnpoints")).add(
        obj("Spawn_Ring", pos=(0, DECK_Y + 1, 0)).player_spawn(SpawnShape.CIRCLE, SpawnUsage.INITIAL, radius=4, shared=True))

    mod.add(obj("Notes").note("Сгенерировано build_mod.py из packs/abandoned-park/minigames/death-carousel/DESIGN.md"))
    new_lighting = not os.path.isfile(os.path.join(os.path.expandvars(workshop), name, "Data", "Lighting.json"))
    out = mod.write(workshop)

    # --- превью для окна Load a saved mod: план сверху
    os.makedirs(os.path.join(HERE, "plan"), exist_ok=True)
    mod.preview_image = os.path.join(HERE, "plan", "preview.png")
    plan_view.render_preview(out, mod.preview_image)
    return style_project(mod.write(workshop), "Death Carousel", replace_lighting=new_lighting)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    out = build(sys.argv[1] if len(sys.argv) > 1 else "Death Carousel", sys.argv[2] if len(sys.argv) > 2 else WORKSHOP)
    print("written:", out)
