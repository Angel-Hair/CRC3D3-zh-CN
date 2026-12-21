"""发行包组装的回归测试：python -m pytest tests -q"""
import importlib.util
import os
import tempfile
import unittest
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_package_module():
    spec = importlib.util.spec_from_file_location(
        'crc3d3_package', os.path.join(REPO, 'build', 'package.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pkg = load_package_module()


class TestBepInExVendor(unittest.TestCase):
    def test_vendor_assets_valid(self):
        self.assertEqual(pkg.verify_bepinex(verbose=False), 0)
        with zipfile.ZipFile(pkg.BEPINEX['archive']) as z:
            names = set(z.namelist())
        for rel in pkg.BEPINEX['files']:
            self.assertIn(rel, names)
        config = open(pkg.BEPINEX['config'], encoding='utf-8-sig').read()
        self.assertEqual(pkg.config_hide_manager_values(config), ['true'])

    def test_config_parser(self):
        text = ('[Chainloader]\n'
                'HideManagerGameObject = false\n'
                '[Other]\n'
                'HideManagerGameObject = true\n')
        self.assertEqual(pkg.config_hide_manager_values(text), ['false'])

    def test_ini_values_and_update(self):
        text = ('[General]\r\n'
                'ignore_disable_switch = false\r\n'
                '[Other]\r\n'
                'ignore_disable_switch = true\r\n')
        self.assertEqual(pkg.ini_values(text, 'General', 'ignore_disable_switch'), ['false'])
        updated = pkg.set_ini_value(text, 'General', 'ignore_disable_switch', 'true')
        self.assertEqual(pkg.ini_values(updated, 'General', 'ignore_disable_switch'), ['true'])
        self.assertEqual(pkg.ini_values(updated, 'Other', 'ignore_disable_switch'), ['true'])
        self.assertIn('\r\n', updated)

    def test_no_scripts_or_docs_in_runtime_subset(self):
        for rel in pkg.BEPINEX['files']:
            self.assertNotIn(rel.lower(), ('install.ps1', 'uninstall.ps1'))
            self.assertFalse(rel.lower().endswith('.xml'), rel)
            self.assertNotEqual(rel.lower(), 'changelog.txt')
        for product, cfg in pkg.PRODUCTS.items():
            self.assertNotIn('scripts_from', cfg, product)


class TestStage(unittest.TestCase):
    def test_stage_bepinex_layout(self):
        with tempfile.TemporaryDirectory() as td:
            pkg.stage_bepinex(td)
            for rel in pkg.BEPINEX['files']:
                self.assertTrue(os.path.isfile(os.path.join(td, *rel.split('/'))), rel)
            self.assertTrue(os.path.isfile(os.path.join(
                td, 'BepInEx', 'config', 'BepInEx.cfg')))
            for dirpath, _dirnames, filenames in os.walk(td):
                for fn in filenames:
                    self.assertFalse(fn.endswith('.xml'), fn)
                    self.assertNotIn(fn.lower(), ('install.ps1', 'uninstall.ps1'))
            self.assertFalse(os.path.exists(os.path.join(td, 'changelog.txt')))

    def test_stage_products(self):
        for product in ('crc', 'kces'):
            with tempfile.TemporaryDirectory() as td:
                stage = os.path.join(td, 'stage')
                pkg.stage_files(product, pkg.read_version(product), stage)
                pkg.verify_package(stage, product)
                self.assertTrue(os.path.isfile(os.path.join(stage, 'winhttp.dll')))
                doorstop = open(os.path.join(stage, 'doorstop_config.ini'),
                                encoding='utf-8-sig').read()
                expected = 'true' if product == 'kces' else 'false'
                self.assertEqual(pkg.ini_values(
                    doorstop, 'General', 'ignore_disable_switch'), [expected])
                self.assertFalse(os.path.exists(os.path.join(stage, 'install.ps1')))
                self.assertFalse(os.path.exists(os.path.join(stage, 'uninstall.ps1')))
                zip_path = os.path.join(td, 'package.zip')
                pkg.make_zip(stage, zip_path)
                with zipfile.ZipFile(zip_path) as z:
                    names = set(z.namelist())
                self.assertIn('BepInEx/config/BepInEx.cfg', names)
                self.assertIn('winhttp.dll', names)
                self.assertFalse(any(name.startswith('stage/') for name in names))


if __name__ == '__main__':
    unittest.main()
