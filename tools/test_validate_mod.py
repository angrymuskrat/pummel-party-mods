"""Checks that the offline validator reports what the game's Mod Validator reports."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

import pmscene as P
import validate_mod as V

TEMPLATE_GUID = '29b6c006-1d40-4b51-acd7-085ca949f42c'


def spawn(name, shared=True, usage=3, players=255, counts=255, active=True, children=()):
    component = P.Component('ModPlayerSpawn', 'guid-' + name)
    component.set('SharedSpawn', b'\1' if shared else b'\0')
    component.set('SpawnUsageType', struct.pack('<i', usage))
    component.set('AllowedPlayers', struct.pack('<i', players))
    component.set('PlayerCountMask', struct.pack('<i', counts))
    return P.GameObject(name, active=active, children=list(children), components=[component])


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'Game'
        (self.root / 'Data').mkdir(parents=True)

    def project(self, roots, respawn=False, rounds=1, end=1, description='Hit things.', preview=TEMPLATE_GUID, builtin=None):
        data = self.root / 'Data'
        P.save(P.Scene(1, 0, list(roots)), str(data / 'MainScene.scene'))
        (data / 'Meta.json').write_text(json.dumps({'ModType': 3}))
        (data / 'MinigameDefinitionData.json').write_text(json.dumps(
            {'Description': description, 'ScreenshotTextureGuid': preview}))
        (data / 'ModSettings.json').write_text(json.dumps({
            'SimpleMinigameSettings': {'NumberOfRounds': rounds, 'EndConditions': end},
            'SimpleModPlayerSettings': {'respawnEnabled': respawn}}))
        (data / 'WorkshopItem.json').write_text(json.dumps({'title': 'Game', 'description': 'x', 'visibility': 3}))
        return V.validate(self.root, builtin={TEMPLATE_GUID} if builtin is None else builtin)

    def titles(self, issues, severity):
        return [text for kind, text in issues if kind == severity]

    def test_one_shared_spawn_is_valid(self):
        issues = self.project([spawn('A')])
        self.assertEqual(self.titles(issues, 'ERROR'), [])
        self.assertEqual(self.titles(issues, 'WARNING'), [])

    def test_no_spawns(self):
        self.assertEqual(self.titles(self.project([P.GameObject('Floor')]), 'ERROR'),
                         ['There are no player spawns in your map.'])

    def test_spawn_under_inactive_parent_is_not_found(self):
        parent = P.GameObject('Off', active=False, children=[spawn('A')])
        self.assertEqual(self.titles(self.project([parent]), 'ERROR'),
                         ['There are no player spawns in your map.'])

    def test_seven_separate_spawns_are_not_enough(self):
        issues = self.project([spawn(f'S{i}', shared=False) for i in range(7)])
        self.assertEqual(self.titles(issues, 'ERROR'), ['There are not enough spawn points for all players.'])
        self.assertEqual(self.titles(self.project([spawn(f'S{i}', shared=False) for i in range(8)]), 'ERROR'), [])

    def test_masks_leave_a_player_and_a_player_count_without_a_spawn(self):
        issues = self.project([spawn('A', players=0b01111111, counts=0b11111110)])
        self.assertEqual(self.titles(issues, 'ERROR'), [
            'No spawn points available when there are 1 players in the game',
            'No spawn points available for player 8'])

    def test_respawn_needs_a_respawn_point_for_every_player(self):
        issues = self.project([spawn('A', usage=1)], respawn=True)
        self.assertEqual(self.titles(issues, 'ERROR'), ['Respawning is enabled but you have no respawn points'])
        issues = self.project([spawn('A', usage=1), spawn('B', usage=2, players=1)], respawn=True)
        self.assertEqual(self.titles(issues, 'ERROR'),
                         [f'Respawning is enabled but you have no respawn points for player {n}' for n in range(2, 9)])

    def test_settings_rules(self):
        issues = self.project([spawn('A')], rounds=0, respawn=True, end=4, description='', preview='')
        self.assertEqual(self.titles(issues, 'ERROR'), ['Number of rounds must be greater than zero'])
        self.assertEqual(self.titles(issues, 'WARNING'), [
            'Empty minigame description.', 'Missing minigame preview image.',
            'Respawns are enabled with Last Man Standing end condition.'])

    def test_preview_states(self):
        placeholder = self.project([spawn('A')])
        self.assertTrue(any('template placeholder' in text for text in self.titles(placeholder, 'PUBLISH')))
        texture = self.root / 'Assets/shot.png'
        texture.parent.mkdir()
        texture.write_bytes(b'png')
        Path(str(texture) + '.pmeta').write_text(json.dumps({'guid': {'serializedGuid': 'aaaaaaaa-0000-0000-0000-000000000001'}}))
        own = self.project([spawn('A')], preview='aaaaaaaa-0000-0000-0000-000000000001')
        self.assertEqual(self.titles(own, 'WARNING'), [])
        self.assertFalse(any('template placeholder' in text for text in self.titles(own, 'PUBLISH')))
        unknown = self.project([spawn('A')], preview='bbbbbbbb-0000-0000-0000-000000000002')
        self.assertEqual(self.titles(unknown, 'WARNING'), ['Missing minigame preview image.'])

    def test_without_game_templates_a_foreign_preview_is_unchecked_not_missing(self):
        issues = self.project([spawn('A')], builtin=set())
        self.assertEqual(self.titles(issues, 'WARNING'), [])
        self.assertTrue(any('templates were not found' in text for text in self.titles(issues, 'UNCHECKED')))


if __name__ == '__main__':
    unittest.main()
