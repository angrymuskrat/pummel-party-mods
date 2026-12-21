"""Offline Mod Validator: the editor's publish gate, read from project files.

Ports the rules of the game's own validator (classes ModMinigameValidator and
ModBoardValidator in Assembly-CSharp.dll, read 2026-12-21) so a build can be
checked without opening the Mod Editor. Titles are the game's own strings: an
ERROR here is what disables "Publish mod to workshop" in the editor.

Not ported, and reported as such:
- "Not all spawn points have solid ground." needs Unity physics (a raycast
  from each initial spawn); the script only lists the spawns to look at.
- Board graph rules (start space, reachability, dead ends, graveyard, trophy
  spaces, ground under spaces): the board is checked for its details only.

PUBLISH lines are not validator rules. They read WorkshopItem.json the way
the publish window (WorkshopPopup) does: things that do not block the button
but decide whether other players can get the mod and tell it apart.

Usage:
    python -B tools/validate_mod.py                  # every project in WorkshopMods
    python -B tools/validate_mod.py <folder>         # every project in <folder>
    python -B tools/validate_mod.py <project>        # one project
    python -B tools/validate_mod.py <...> out.json   # also write a JSON report
Read-only. Exit code 1 if any project has an ERROR, 2 if no project was found.
"""
from pathlib import Path
import json, re, struct, sys
import pmscene as P
import pmgen as G

UUID = re.compile(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')
MOD_TYPE_MINIGAME = 3                      # Meta.json ModType of every minigame project
END_REMAINING_PLAYERS_ALIVE = 4            # SimpleMinigameEndCondition.RemainingPlayersAlive
USAGE_INITIAL, USAGE_RESPAWN = 1, 2        # ModSpawnUsageType
DEFAULT_WORKSHOP_ID = 256                  # WorkshopPopup.PublishMod: 256 means "never published"
VISIBILITY = {0: 'Public', 1: 'Friends Only', 2: 'Private', 3: 'Unlisted'}  # Steam ERemoteStoragePublishedFileVisibility
PREVIEW_LIMIT = 1024 * 1024                # WorkshopPopup: "preview images must be less than 1 Megabyte"


def load_json(path):
    return json.loads(path.read_text('utf-8-sig')) if path.exists() else None


def template_guids():
    """Asset GUIDs the editor templates themselves point at: built in, so they resolve."""
    found = set()
    root = Path(G.GAME_TEMPLATES).parent
    if root.exists():
        for p in root.rglob('*.json'):
            found.update(m.lower() for m in UUID.findall(p.read_text('utf-8-sig', errors='ignore')))
    return found


def project_asset_guids(root):
    found = {}
    for p in root.rglob('*.pmeta'):
        meta = load_json(p)
        guid = (meta.get('guid') or {}).get('serializedGuid') if isinstance(meta, dict) else None
        if guid:
            found[guid.lower()] = p.with_suffix('')
    return found


def active_spawns(scene):
    """What Object.FindObjectsOfType<ModPlayerSpawn>() returns: spawns on objects active in the hierarchy."""
    found = []

    def walk(go, parent_active):
        active = parent_active and go.active
        spawn = go.component('ModPlayerSpawn')
        if spawn and active:
            found.append((go, spawn))
        for child in go.children:
            walk(child, active)

    for root in scene.roots:
        walk(root, True)
    return found


def i32(component, name, default):
    prop = component.prop(name)
    return struct.unpack('<i', prop.raw[:4])[0] if prop else default


def flag(component, name, default):
    prop = component.prop(name)
    return prop.raw[:1] == b'\1' if prop else default


def preview_state(guid, assets, builtin):
    """'set' / 'template' / 'missing' / 'unknown' for a preview image GUID."""
    guid = (guid or '').lower()
    if not guid or guid == G.GUID_EMPTY:
        return 'missing'
    if guid in assets:
        return 'set' if assets[guid].exists() else 'missing'
    if not builtin:
        return 'unknown'      # no game install to read the built-in GUIDs from: cannot tell placeholder from broken
    return 'template' if guid in builtin else 'missing'


def validate_minigame(root, issues, assets, builtin):
    error = lambda title: issues.append(('ERROR', title))
    warning = lambda title: issues.append(('WARNING', title))
    data = root / 'Data'

    # ValidateMinigameDefinition. Without the file the game keeps its defaults,
    # "Minigame Description" and no preview.
    definition = load_json(data / 'MinigameDefinitionData.json') or {'Description': 'Minigame Description'}
    if not definition.get('Description'):
        warning('Empty minigame description.')
    preview = preview_state(definition.get('ScreenshotTextureGuid'), assets, builtin)
    if preview == 'missing':
        warning('Missing minigame preview image.')
    elif preview == 'template':
        issues.append(('PUBLISH', 'Preview Image is the editor template placeholder: every such game looks the same in the ruleset menu'))
    elif preview == 'unknown':
        issues.append(('UNCHECKED', 'Preview Image points outside the project and the game templates were not found'))

    # ValidateMinigameSettings.
    settings = load_json(data / 'ModSettings.json') or {}
    game = settings.get('SimpleMinigameSettings', {})
    player = settings.get('SimpleModPlayerSettings', {})
    respawn = bool(player.get('respawnEnabled'))
    if game.get('NumberOfRounds', 1) <= 0:
        error('Number of rounds must be greater than zero')
    # The game compares the whole flags field, not one bit.
    if game.get('EndConditions') == END_REMAINING_PLAYERS_ALIVE and respawn:
        warning('Respawns are enabled with Last Man Standing end condition.')

    # ValidateSpawnPoints.
    spawns = active_spawns(P.load(str(data / 'MainScene.scene')))
    if not spawns:
        error('There are no player spawns in your map.')
        return
    initial = [c for _, c in spawns if i32(c, 'SpawnUsageType', 3) & USAGE_INITIAL]
    respawns = [c for _, c in spawns if i32(c, 'SpawnUsageType', 3) & USAGE_RESPAWN]
    allows = lambda c, index: bool(i32(c, 'AllowedPlayers', 255) & (1 << index))
    if respawn:
        if not respawns:
            error('Respawning is enabled but you have no respawn points')
        else:
            for index in range(8):
                if not any(allows(c, index) for c in respawns):
                    error(f'Respawning is enabled but you have no respawn points for player {index + 1}')
    for index in range(8):
        if not any(i32(c, 'PlayerCountMask', 255) & (1 << index) for c in initial):
            error(f'No spawn points available when there are {index + 1} players in the game')
        if not any(allows(c, index) for c in initial):
            error(f'No spawn points available for player {index + 1}')
    shared = sum(1 for c in initial if flag(c, 'SharedSpawn', True))
    if len(initial) - shared < 8 and shared == 0:
        error('There are not enough spawn points for all players.')
    issues.append(('UNCHECKED', f'"Not all spawn points have solid ground." needs the editor: {len(initial)} initial spawns'))


def validate_board(root, issues, assets, builtin):
    details = load_json(root / 'Data/MapDetails.json') or {}
    if not details.get('Description'):
        issues.append(('WARNING', 'Empty board description.'))
    preview = preview_state((details.get('PreviewImageGuid') or {}).get('serializedGuid'), assets, builtin)
    if preview == 'missing':
        issues.append(('WARNING', 'Missing board preview image.'))
    elif preview == 'template':
        issues.append(('PUBLISH', 'Preview Image is the editor template placeholder'))
    elif preview == 'unknown':
        issues.append(('UNCHECKED', 'Preview Image points outside the project and the game templates were not found'))
    issues.append(('UNCHECKED', 'board graph rules (start, reachability, dead ends, graveyard, trophy spaces, ground) need the editor'))


def publish_notes(root, issues):
    item = load_json(root / 'Data/WorkshopItem.json') or {}
    note = lambda text: issues.append(('PUBLISH', text))
    if not item.get('title'):
        note('Workshop title is empty')
    if not item.get('description'):
        note('Workshop description is empty')
    visibility = item.get('visibility')
    if visibility == 2:
        note('visibility is Private: only the author can get the mod, set Unlisted or Public before a network game')
    elif visibility == 1:
        note('visibility is Friends Only: only the author\'s Steam friends can get the mod')
    if item.get('publishedFileId', DEFAULT_WORKSHOP_ID) == DEFAULT_WORKSHOP_ID:
        note('not published yet (publishedFileId 256)')
    square = ((item.get('previewImageGuid') or {}).get('serializedGuid') or G.GUID_EMPTY)
    if square == G.GUID_EMPTY:
        note('Square Preview is not set')
    for extra in item.get('previewFiles') or []:
        path = Path(extra) if isinstance(extra, str) else None
        if path and path.exists() and path.stat().st_size >= PREVIEW_LIMIT:
            note(f'preview file over 1 MB: {path.name}')


def validate(root, builtin=None):
    """Return [(severity, text)] for one project folder."""
    root = Path(root)
    builtin = template_guids() if builtin is None else builtin
    issues = []
    meta = load_json(root / 'Data/Meta.json') or {}
    assets = project_asset_guids(root)
    if (root / 'Data/MapDetails.json').exists():
        validate_board(root, issues, assets, builtin)
    elif meta.get('ModType', MOD_TYPE_MINIGAME) == MOD_TYPE_MINIGAME:
        validate_minigame(root, issues, assets, builtin)
    else:
        issues.append(('UNCHECKED', f'unknown ModType {meta.get("ModType")}'))
    publish_notes(root, issues)
    return issues


def projects(path):
    path = Path(path)
    if (path / 'Data/MainScene.scene').exists():
        return [path]
    if not path.is_dir():
        return []
    return sorted(p for p in path.iterdir() if (p / 'Data/MainScene.scene').exists())


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    args = sys.argv[1:]
    target = Path(args[0]) if args else Path.home() / 'AppData/LocalLow/Rebuilt Games/Pummel Party/WorkshopMods'
    builtin = template_guids()
    report = []
    for root in projects(target):
        issues = validate(root, builtin)
        errors = sum(1 for severity, _ in issues if severity == 'ERROR')
        warnings = sum(1 for severity, _ in issues if severity == 'WARNING')
        print(f'{root.name}: {"FAIL" if errors else "PASS"} ({errors} errors, {warnings} warnings)')
        for severity, text in issues:
            print(f'  {severity:9} {text}')
        report.append(dict(name=root.name, errors=errors, warnings=warnings,
                           issues=[dict(severity=s, text=t) for s, t in issues]))
    if len(args) > 1:
        Path(args[1]).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    if not report:
        print('no projects in', target)
        sys.exit(2)
    sys.exit(int(any(r['errors'] for r in report)))
