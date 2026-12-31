"""Offline placement and crop regressions for the model catalog."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/assets'))
import model_compare  # noqa: E402
from lib.voxlib import write_vox_list  # noqa: E402
from model_catalog import catalog, catalog_issues, compositions  # noqa: E402


class ModelCatalogTests(unittest.TestCase):
    def make_assets(self, *files):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        assets = Path(temp.name) / 'assets'
        for file in files:
            path = assets / 'models' / (file + '.vox')
            path.parent.mkdir(parents=True, exist_ok=True)
            write_vox_list(str(path), 1, 1, 1, [(0, 0, 0, 1)], [(20, 40, 60)])
        return assets

    def test_suppression_masks_are_distinct_from_incomplete_files(self):
        assets = self.make_assets('placeholder')
        name = 'models/placeholder.vox'
        (assets / 'pack.ini').write_text(f'sprite A model={name}\n')
        write_vox_list(str(assets / name), 1, 1, 1, [], [])
        self.assertEqual(catalog(assets), {})
        self.assertEqual(catalog_issues(assets), [])
        (assets / name).write_bytes(b'VOX ')
        self.assertTrue(catalog_issues(assets))

    def test_nested_props_and_unbound_files_are_independent(self):
        assets = self.make_assets('props/shop/chair', 'props/shop/table', 'new', 'characters/team/hero/idle',
                                  'characters/team/hero/run')
        entries = catalog(assets)
        self.assertEqual(len(entries), 4)
        self.assertEqual(entries['models/characters/team/hero'].kind, 'poses')
        self.assertEqual(entries['models/props/shop/chair.vox'].kind, 'model')
        self.assertIn('models/new.vox', entries)
        self.assertEqual(len(catalog_issues(assets)), 5)

    def test_new_part_published_before_binding_then_reused(self):
        assets = self.make_assets('props/a', 'detail/sign')
        (assets / 'packs').mkdir()
        (assets / 'pack.ini').write_text('include packs/new.ini\n')
        pack = assets / 'packs/new.ini'
        pack.write_text('prop A model=models/props/a.vox clear=-2,-2,2,2\n')
        self.assertEqual(len(catalog(assets)), 2)
        with pack.open('a') as stream:
            stream.write('prop A model=../models/detail/sign.vox clear=0,0,0,0 origin=1,2,3\n')
        self.assertEqual(catalog_issues(assets), [])
        self.assertEqual(list(catalog(assets)), ['models/props/a.vox'])
        with pack.open('a') as stream:
            stream.write('sprite B model=models/detail/sign.vox\n')
        entries = catalog(assets)
        self.assertIn('models/detail/sign.vox', entries)
        self.assertEqual(entries['models/props/a.vox'].shared, ('models/detail/sign.vox',))

    def test_repeated_layouts_keep_walk_gates_separate(self):
        assets = self.make_assets('a', 'b', 'c')
        (assets / 'pack.ini').write_text(''.join(
            f'prop {anchor} model=models/{name}.vox clear=0,0,0,0{gate}\n'
            for anchor in ('A', 'B') for name, gate in [('a', ''), ('b', ''), ('c', ' open_back=1')]))
        entries = catalog(assets)
        self.assertEqual(entries['models/a.vox'].files, ['models/a.vox', 'models/b.vox'])
        self.assertEqual(entries['models/c.vox'].kind, 'model')

    def test_animation_preserves_declared_order_and_reference_for_frames_only(self):
        assets = self.make_assets('prop/z', 'prop/a')
        names = ['models/prop/z.vox', 'models/prop/a.vox']
        (assets / 'pack.ini').write_text(f"prop A model={names[0]} frames={','.join(names)} clear=0,0,0,0\n")
        entry = catalog(assets)[names[0]]
        self.assertEqual(entry.kind, 'poses')
        self.assertEqual(entry.files, names)
        out = assets.parent / 'out'
        with patch.object(model_compare, 'ROOT', assets.parent), patch.object(model_compare, 'find_reference'):
            self.assertEqual(model_compare.bindings(names[1])[0][2]['model'], names[1])
            model_compare.find_reference.return_value = None
            model_compare.entity_sheet(names[0], out, assets.parent, Path('missing'), None)
        rows = (out / 'frames.tsv').read_text().splitlines()[1:]
        self.assertEqual([row.split('\t')[1] for row in rows], names)
        self.assertEqual(len((out / 'frame-0000.tsv').read_text().splitlines()), 1)

    def test_light_reference_uses_selected_frame_and_exact_stamp(self):
        names = ['models/bolt_a.vox', 'models/bolt_b.vox']
        opts = dict(light='1', model=names[1], frames=','.join(names), clear='0,-2,0,-1', foot='0,2')
        with patch.object(model_compare.subprocess, 'run') as run:
            model_compare.rom_bg_reference([('prop', 'A', opts)], Path(sys.executable), Path('fixture.gba'))
        self.assertEqual(run.call_args.args[0][-1], 'light 1 1 0 0 0 1 A 0 0')

    def test_active_catalog_covers_every_file(self):
        self.assertEqual(catalog_issues(ROOT / 'assets'), [])

    def test_confirmed_placements_keep_shared_files_and_repeat_instances(self):
        with tempfile.TemporaryDirectory() as folder:
            assets = Path(folder)
            (assets / 'models').mkdir()
            (assets / 'pack.ini').write_text('include placements.ini\n')
            for name in ('tower', 'wing', 'tree', 'other', 'optional'):
                (assets / 'models' / (name + '.vox')).touch()
            (assets / 'placements.ini').write_text(
                'prop A confirm=B@1,0 model=models/tower.vox clear=-4,-5,4,0\n'
                'prop A confirm=B@1,0 model=models/wing.vox clear=-3,-2,3,0\n'
                'prop A confirm=B@1,0 model=models/tree.vox clear=0,0,0,0 origin=-2,0,0\n'
                'prop A confirm=B@1,0 model=models/tree.vox clear=0,0,0,0 origin=2,0,0\n'
                'prop C model=models/tree.vox clear=-1,-1,1,1\n'
                'prop A confirm=D@1,0 model=models/other.vox clear=-1,-1,1,1\n'
                'prop A confirm=B@1,0 blocked=1 model=models/optional.vox clear=-1,-1,1,1\n')
            [(owned, parts)] = compositions(assets)
            self.assertEqual(owned, ['models/tower.vox', 'models/wing.vox'])
            self.assertEqual(len(parts), 4)
            self.assertEqual([p[2]['origin'] for p in parts[-2:]], ['-2,0,0', '2,0,0'])

    def test_hq_has_one_query_and_four_distinct_transforms(self):
        base = 'models/buildings/capsule_corp_'
        group, parts = next((files, parts) for files, parts in compositions(ROOT / 'assets')
                            if base + 'logo.vox' in files)
        names = ('dome_west', 'dome_east', 'logo', 'portico')
        self.assertEqual(group, [base + name + '.vox' for name in names])
        [(_, _, opts)] = model_compare.reference_entries(parts)
        left, _, right, _ = model_compare._prop_bounds(opts)
        self.assertLessEqual(left, -31)
        self.assertGreaterEqual(right, 32)
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / 'frame.png'
            model_compare.orbit_frame(image, group[0], parts, None)
            rows = [line.split('\t') for line in image.with_suffix('.tsv').read_text().splitlines()]
            self.assertEqual([Path(r[0]).name for r in rows], [Path(name).name for name in group])
            self.assertEqual([float(r[1]) for r in rows], [1, 1, 1, 0.5])
            self.assertEqual([tuple(map(float, r[3:])) for r in rows],
                             [(-119.5, 0, -60), (135.5, 0, -60), (8, 62, 36), (8, 0, 56)])

    def test_reference_allows_roof_above_clear_mask(self):
        [(_, _, opts)] = model_compare.bindings('models/buildings/cabin_house.vox')
        self.assertLessEqual(model_compare._prop_bounds(opts)[1], -13)

    def test_all_poses_publish_in_natural_order_without_a_rom(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(model_compare, 'ROOT', Path(folder)):
            base = Path(folder)
            poses = base / 'assets/models/category/poses'
            poses.mkdir(parents=True)
            for i in [10, 1, 2]:
                (poses / f'pose_{i}.vox').touch()
            out = base / 'out'
            model_compare.entity_sheet('models/category/poses', out, base, base / 'missing', None)
            rows = (out / 'frames.tsv').read_text().splitlines()
            self.assertEqual(rows[0], '3')
            self.assertEqual([Path(row.split('\t')[1]).stem for row in rows[1:]], ['pose_1', 'pose_2', 'pose_10'])
            for row in rows[1:]:
                image = out / row.split('\t')[0]
                self.assertTrue(image.is_file() and image.with_suffix('.tsv').is_file())


if __name__ == '__main__':
    unittest.main()
