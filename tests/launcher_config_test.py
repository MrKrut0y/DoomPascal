"""Exercise the Windows launcher.cfg parser without a game installation."""
import codecs
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import launcher_config as cfg


def fixture():
    return b'\n'.join(key + (b' 59636' if key == cfg.NVIDIA else b' 0')
                      for key in sorted(cfg.REQUIRED, reverse=True))


class ConfigTests(unittest.TestCase):
    def test_format(self):
        for eol in (b'\n', b'\r\n'):
            for bom in (b'', codecs.BOM_UTF8):
                for end in (b'', eol):
                    data = bom + b'// rgl_minNvidiaDriverVersion 59636' + eol + eol
                    data += fixture().replace(b'\n', eol).replace(b' 59636', b'\t"59636"  // GPU') + end
                    expected = data.replace(b'"59636"', b'"58278"')
                    expected += (b'' if end else eol) + cfg.HAGS + b' 0' + eol
                    self.assertEqual(cfg.prepare(data, True), expected)
                    self.assertEqual(cfg.prepare(expected, True), expected)
                    self.assertEqual(cfg.prepare(data, False), data)

    def test_existing_settings(self):
        for version in (b'0', b'57200', b'58278', b'59000'):
            data = fixture().replace(b'59636', version) + b'\n  ' + cfg.HAGS + b' "1" // keep'
            expected = data.replace(b'59000', b'58278').replace(b'"1"', b'"0"')
            self.assertEqual(cfg.prepare(data, True), expected)
            self.assertEqual(cfg.prepare(data, False), data)

    def test_validate_layers(self):
        base = fixture() + b'\n'
        self.assertNotIn(b'rgl_validateLayers', cfg.prepare(base, True))
        for value in (b'0', b'1', b'"1" // keep'):
            data = base + b'rgl_validateLayers ' + value + b'\n'
            expected = data.replace(b'59636', b'58278') + cfg.HAGS + b' 0\n'
            self.assertEqual(cfg.prepare(data, True), expected)
            self.assertEqual(cfg.prepare(expected, True), expected)
        for value in (b'2', b'01', b'true', b'1\nrgl_validateLayers 0'):
            with self.assertRaises(cfg.ConfigError):
                cfg.prepare(base + b'rgl_validateLayers ' + value, True)

    def test_reject_invalid(self):
        valid = fixture()
        for data in (b'', valid.split(b'\n', 1)[1], valid + b'\x00', valid + b'\nexec a',
                     valid + b'\nrgl_new 1', valid + b'\n' + cfg.NVIDIA + b' 0',
                     valid + b'\n' + cfg.HAGS + b' 2', valid + b'\n//' + b'x'*cfg.LIMIT,
                     valid.replace(b'59636', b'59636;cmd'), valid.replace(b'59636', b'"0'),
                     valid.replace(b'59636', b'-1'), valid.replace(b'59636', b'1\rabc')):
            for patch in (True, False):
                with self.assertRaises(cfg.ConfigError):
                    cfg.prepare(data, patch)

    def test_driver_policy(self):
        for data in (fixture().replace(b'59636', b'60000'),
                     fixture().replace(cfg.EXACT + b' 0', cfg.EXACT + b' 1')):
            self.assertEqual(cfg.prepare(data, False), data)
            with self.assertRaises(cfg.ConfigError):
                cfg.prepare(data, True)

    def test_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'launcher.cfg'
            with self.assertRaisesRegex(cfg.ConfigError, 'missing'):
                cfg.read(path, True)
            data = b'// comment\nprivate text'
            path.write_bytes(data)
            with self.assertRaises(cfg.ConfigError) as result:
                cfg.read(path, True)
            for message in (str(result.exception), result.exception.ru):
                self.assertIn('2\nSHA-256: ' + hashlib.sha256(data).hexdigest(), message)
                self.assertNotIn('private', message)


if __name__ == '__main__':
    unittest.main()
