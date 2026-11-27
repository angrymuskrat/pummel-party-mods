---
name: pummel-party-build-check
description: Use after any change to a Pummel Party minigame builder (build_mod.py, *_common.py, core_style/park_style, an asset generator) or to tools/pmgen.py / tools/pmscene.py, and before calling such a change done or handing it to playtest. Builds every affected game into a fresh staging folder outside WorkshopMods, runs roundtrip, the structural audit, the group checkers, plan_view and the unit tests that apply, cleans up the builders' side effects in the repo, and reports what was and was not verified. Does not install into WorkshopMods, run the game or the editor.
---

# Сборка и проверка мини-игры

Проверка идёт по копии, собранной в новую временную папку **под штатным именем игры**, а не по установленному проекту. Так `WorkshopMods` не трогается, а аудит и групповые проверки находят игру: они ищут проекты по штатным именам. Mod Validator, игра и сеть остаются за пользователем ([`PLAYTEST.md`](../../../packs/abandoned-park/PLAYTEST.md)).

## 1. Какие игры затронуты

| Что изменено | Что собирать |
| --- | --- |
| `minigames/<игра>/build_mod.py` | эту игру |
| `assets/art-direction/core_style.py` | десять индивидуальных игр (таблица в п. 2) |
| `finale_common.py`, `assets/finale/generate_finale.py` | финальную группу |
| `expansion_common.py`, `assets/expansion/generate_assets.py` | группы расширения и финала, Barrel Alley, обе пробы V3: `finale_common` и `mechanic-prototypes/common.py` импортируют `expansion_common` |
| `reserve_common.py`, `assets/art-direction/park_style.py` | то же, что для `expansion_common`: цепочка `park_style` ← `reserve_common` ← `expansion_common` |
| `mechanic-prototypes/common.py`, `mechanic-prototypes/barrel-bends/*`, `assets/art-direction/build_references.py` | Barrel Alley и обе пробы V3 |
| `tools/pmgen.py`, `tools/pmscene.py`, `pummel-party-level-design/scripts/plan_view.py` | все 21 игру и пробы V3: `plan_view` рисует превью и планы при сборке, а `generate_assets` берёт из него `Canvas` |

Граф импортов сверен 2026-11-27. Таблица — ориентир: точный список потребителей модуля даёт поиск, где `archive/` — снятые игры. Модуль, который сам импортируется другими модулями (как `expansion_common` в `finale_common`), искать и по их именам:

```powershell
git grep -l -w <модуль> -- packs/abandoned-park ':!packs/abandoned-park/archive'
```

## 2. Сборка в новую папку

Создать пустую родительскую папку и собирать в неё **с явными аргументами**. Сборщик без аргументов пишет прямо в `WorkshopMods` и перезаписывает установленный проект: так не запускать.

```powershell
$out = Join-Path ([IO.Path]::GetTempPath()) ('rusted-check-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory $out | Out-Null
```

У сборщиков три формы CLI (сверено по `if __name__` каждого сборщика 2026-11-27):

| Игры | Команда из корня репозитория |
| --- | --- |
| Десять индивидуальных: tickets (Ticket Rush), death-carousel, coaster-run, mascot-throne, cannonball (Human Cannonball), mascot-range, sugar-rush, tilt-house, searchlights, bumper-cars | `python -B packs/abandoned-park/minigames/<slug>/build_mod.py '<Имя>' $out` |
| Группа расширения: lost-and-found (Lost & Found), counterfeit-mascots, shadow-theatre, crossed-wires, boiler-jackpot | то же: `'<Имя>' $out` |
| Финальная группа: broken-clock, emergency-exit, false-alarm, last-sale, trap-operators | то же: `'<Имя>' $out` |
| Barrel Alley | `python -B packs/abandoned-park/minigames/barrel-alley/build_mod.py $out` — папка **первым** аргументом, имя вторым и необязательно |
| Пробы V3 | `python -B packs/abandoned-park/minigames/mechanic-prototypes/<counterfeit-carts\|barrel-bends>/build_mod.py $out` |

- Имя — штатное, как в `NAMES` у [`audit_playtest.py`](../../../tools/audit_playtest.py). Пустая строка `''` не значит «по умолчанию»: проект запишется прямо в `$out`.
- Barrel Alley и пробы V3 отказываются писать в папку, где проект уже есть (`FileExistsError`). Для повторной сборки нужна новая `$out`.
- После каждого запуска проверить `$LASTEXITCODE`.
- Время на этой конфигурации: индивидуальная игра около 1 с, группа расширения около 30 с.

## 3. Проверки

Запускать всё, что относится к изменению. Каждая команда возвращает ненулевой код при ошибке.

1. **Roundtrip сцены** — для каждой собранной игры:
   ```powershell
   python -B tools/pmscene.py roundtrip "$out/<Имя>/Data/MainScene.scene"
   ```
   `OK` значит, что сцена прочитана и записана в те же байты.
2. **Структурный аудит** папки сборки:
   ```powershell
   python -B tools/audit_playtest.py $out
   ```
   Для каждой найденной игры печатает `PASS` или `FAIL` с причинами: ссылки на несуществующие GUID, повторы GUID компонентов, Logic и Trigger на одном объекте, масштаб, битые PNG, WAV и OBJ, стартовые спавны. Отсутствующие в папке игры помечены `SKIP`; это не ошибка.
3. **Групповые проверки.** Ищут игры группы под штатными именами и падают на первой отсутствующей, поэтому собирать всю группу в одну `$out`:
   - расширение — `python -B packs/abandoned-park/minigames/check_expansion.py $out`;
   - финал — `python -B packs/abandoned-park/minigames/check_finale.py $out`;
   - пробы V3 — `python -B packs/abandoned-park/minigames/mechanic-prototypes/check_prototypes.py $out`. Он переписывает отслеживаемый `CHECKS.json` (п. 4).
4. **План, если менялась расстановка.** Группы расширения и финала, Barrel Alley и пробы рисуют `plan/` сами при сборке. Индивидуальные сборщики обновляют только `plan/preview.png`, поэтому полный план для них построить отдельно:
   ```powershell
   python -B .claude/skills/pummel-party-level-design/scripts/plan_view.py "$out/<Имя>" --out packs/abandoned-park/minigames/<slug>/plan
   ```
   Затем прочитать `plan.png`, оба `elevation_*.png` и `plan.txt` по скиллу `pummel-party-level-design`.
5. **Тесты генератора**, если менялись `tools/`:
   ```powershell
   python -B -m unittest discover -s tools -p "test_*.py"
   ```

## 4. Что сборка меняет в репозитории

Сборщики пишут не только в `$out`. Перед сборкой посмотреть `git status --short`, после неё — снова.

- `minigames/<игра>/plan/` — превью и планы. Ожидаемо меняются, если менялась расстановка или оформление.
- `minigames/<игра>/BUILD.json` у групп расширения и финала, Barrel Alley и проб V3; у десяти индивидуальных его нет. При сборке в пустую папку GUID объектов новые, и в `BUILD.json` меняются только они: такой дифф — шум. Проверить, что изменились только GUID:
  ```powershell
  git diff -U0 -- '*BUILD.json' | Select-String '^[+-] ' | Select-String -NotMatch '"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}"'
  ```
  Пустой вывод значит шум: откатить файл через `git checkout -- <файл>`. Изменения, которые были в этих файлах до сборки, не откатывать.
- `mechanic-prototypes/CHECKS.json` переписывает `check_prototypes.py`. В нём `scene_sha256` сцен, а он меняется вместе с GUID при каждой сборке в пустую папку. Если пробы и их модули не менялись, откатить; иначе оставить в диффе.
- Группы расширения и финала копируют снимки в `local/expansion-views/` и `local/finale-views/`. Эти папки вне git.

Если изменение затрагивает план или превью, обновлённые файлы остаются в диффе вместе с правкой сборщика.

## 5. Установка в `WorkshopMods` — не часть проверки

Проверенная папка `$out/<Имя>` ставится копированием в `WorkshopMods/<Имя>`. Если проект с таким именем уже есть, в нём могут быть ручные правки из редактора. Перед заменой сохранить его копию вне git (`EDITING.md`, шаг 4). Ставить только по просьбе пользователя.

## 6. Отчёт

Сказать, что собрано и где, и перечислить, что проверено и что нет:

```
Собрано: <игры> в <$out>, штатные имена.
Проверено: roundtrip OK ×N; audit PASS ×N; check_<группа> PASS; тесты tools OK; plan_view — <что видно>.
Дифф сборки: plan/ <изменён / без изменений>; BUILD.json — только GUID, откатан.
Не проверено: Mod Validator, игра, сеть (PLAYTEST.md); установка в WorkshopMods не выполнялась.
```

Если проверка упала, прислать её вывод и сказать, что игра не готова.
