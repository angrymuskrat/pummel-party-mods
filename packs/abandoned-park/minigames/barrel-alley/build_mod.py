"""Barrel Alley: трасса Barrel Bends V3 со счётом из ревью 2026-11-22 (REVIEW.md, раздел 8).

Запуск из корня репозитория:  python packs/abandoned-park/minigames/barrel-alley/build_mod.py ПАПКА_СБОРКИ [имя мода]
Пишет новый проект в ПАПКА_СБОРКИ; существующий проект не перезаписывает (mechanic-prototypes/common.complete).
Установка в WorkshopMods — копированием готовой папки после проверки (DESIGN.md, «Сборка»).
"""
from pathlib import Path
import importlib.util
import sys

HERE = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location(
    "barrel_bends", HERE.parents[1] / "mechanic-prototypes" / "barrel-bends" / "build_mod.py")
bends = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bends)

TURN = 20          # каждый пройденный поворот (площадки 1–4)
TOUCH = -1         # каждое касание бочкой; счёт может уйти в минус (Change Score, до −32768)
FINISH = 100       # финиш
ORDER = (5, 4, 3, 2, 1)   # надбавка первым пяти финишировавшим

SCORING = dict(
    turn=TURN, touch=TOUCH, finish=FINISH, order=ORDER,
    description="Rusted Park: climb the broken switchbacks against barrel traffic. Turn +20, finish +100, "
                "first finishers +5/+4/+3, each barrel hit -1. / Бочковой подъём: поворот +20, финиш +100, "
                "первым +5/+4/+3, касание бочки −1.",
    rules=f"Вверх! Поворот +{TURN}, финиш +{FINISH}, первым +{ORDER[0]}…, бочка {TOUCH}. / "
          f"Climb! Turn +{TURN}, finish +{FINISH}, first +{ORDER[0]}…, barrel {TOUCH}.",
)


def build(destination, name="Barrel Alley"):
    return bends.build(Path(destination), name=name, scoring=SCORING, source=str(HERE))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit("укажите новую папку сборки")
    print(build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "Barrel Alley"))
