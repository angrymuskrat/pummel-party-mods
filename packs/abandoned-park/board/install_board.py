"""Ставит снимок доски Rusted · Midway из board/project/ в WorkshopMods редактора.

Исходника-сборщика у доски нет: проект собран вне репозитория. До переделки доски (этап 3) снимок project/
и manifest.json — её версионированный исходник. Запуск из корня репозитория:

    python packs/abandoned-park/board/install_board.py             # проверить, совпадает ли установка со снимком
    python packs/abandoned-park/board/install_board.py --install   # скопировать снимок в WorkshopMods
    python packs/abandoned-park/board/install_board.py --snapshot  # обновить снимок из WorkshopMods (после правки в редакторе)
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

NAME = "Rusted · Midway"
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(HERE, "project")
MANIFEST = os.path.join(HERE, "manifest.json")
WORKSHOP = os.path.expandvars(r"%USERPROFILE%\AppData\LocalLow\Rebuilt Games\Pummel Party\WorkshopMods")


def digest(folder):
    out = {}
    for root, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, folder).replace(os.sep, "/")
            with open(p, "rb") as fh:
                out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return dict(sorted(out.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--snapshot", action="store_true")
    ap.add_argument("--workshop", default=WORKSHOP)
    a = ap.parse_args()
    target = os.path.join(a.workshop, NAME)
    if a.snapshot:
        shutil.rmtree(PROJECT, ignore_errors=True)
        for sub in ("Assets", "Data"):
            shutil.copytree(os.path.join(target, sub), os.path.join(PROJECT, sub))
    if a.install:
        for sub in ("Assets", "Data"):
            shutil.rmtree(os.path.join(target, sub), ignore_errors=True)
            shutil.copytree(os.path.join(PROJECT, sub), os.path.join(target, sub))
    snap = digest(PROJECT)
    if a.snapshot:
        with open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"project": NAME, "files": snap}, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    with open(MANIFEST, encoding="utf-8") as fh:
        want = json.load(fh)["files"]
    if snap != want:
        sys.exit("снимок project/ не совпадает с manifest.json: обновите его через --snapshot")
    inst = digest(target) if os.path.isdir(target) else {}
    diff = sorted(k for k in set(want) | set(inst) if want.get(k) != inst.get(k))
    print(f"{len(want)} файлов в снимке; отличий от WorkshopMods/{NAME}: {len(diff)}")
    for k in diff[:20]:
        print("  ", k)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
