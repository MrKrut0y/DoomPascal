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


class MergeTests(unittest.TestCase):
    def merge(self,original,edit,*,driver=None,legacy=False):
        applied=cfg.prepare(original,True,nvidia_version=driver)
        current=edit(applied)
        digest=hashlib.sha256(applied).hexdigest()
        result=cfg.merge(original,digest,current,applied=None if legacy else applied)
        self.assertEqual(cfg.merge(original,digest,result,applied=applied),result)
        return result

    def test_external_change_old_sessions(self):
        for eol in (b'\r\n',b'\n'):
            for end in (eol,b''):
                for driver in (58129,58278,None):
                    data=codecs.BOM_UTF8+fixture().replace(b'\n',eol)+end
                    note=b'// mod'+eol
                    with self.subTest(driver=driver,eol=eol,end=end):
                        self.assertEqual(self.merge(data,lambda b:b.replace(b'rgl_showOBSWarning 0',b'rgl_showOBSWarning 1'),driver=driver,legacy=True),
                                         data.replace(b'rgl_showOBSWarning 0',b'rgl_showOBSWarning 1'))
                        self.assertEqual(self.merge(data,lambda b:b+note,driver=driver,legacy=True),
                                         data.rstrip(b'\r\n')+eol+note)

    def test_same_key_conflict(self):
        before=fixture()+b'\n'+cfg.HAGS+b' 1\n'
        for driver in (58129,58278):
            result=self.merge(before,lambda b:b.replace(str(driver).encode(),b'57000'),driver=driver)
            self.assertEqual(result,before.replace(b'59636',b'57000'))
        self.assertEqual(self.merge(fixture(),lambda b:b.replace(cfg.HAGS+b' 0',cfg.HAGS+b' 1')),before)
        self.assertEqual(self.merge(before,lambda b:b.split(cfg.HAGS)[0]),fixture()+b'\n')

    def test_format_and_order(self):
        data=fixture().replace(b'59636',b'059636')+b'\n'+cfg.HAGS+b' 1'
        def edit(b):
            lines=b.replace(b'58278',b'"58278" // ext').splitlines()
            return codecs.BOM_UTF8+b'\r\n'.join(reversed(lines))+b'\r\nrgl_validateLayers 1\r\n'
        self.assertEqual(self.merge(data,edit),edit(data.replace(b'059636',b'"059636" // ext')))

    def test_preserve_comments_and_extra_settings(self):
        data=fixture()+b'\n'
        extra=b'// '+cfg.NVIDIA+b' 58278\nrgl_anotherMod 25\n'
        result=self.merge(data,lambda b:b.rstrip()+b' // keep\n'+extra)
        self.assertEqual(result,data+b'// keep\n'+extra)
        with self.assertRaises(cfg.ConfigError):
            cfg.prepare(result,True)  # launch policy stays strict

    def test_untrusted_or_invalid(self):
        data=fixture()
        active=cfg.prepare(data,True)
        digest=hashlib.sha256(active).hexdigest()
        for bad in (b'',active+b'\x00',active+b'x'*cfg.LIMIT,active+b'rgl_minNvidiaDriverVersion 1',
                    active+b'rgl_showHAGSStartupWarning 0',active+b'rgl_MINNVIDIADRIVERVERSION 1',
                    active+b'rgl_showHAGSStartupWarning invalid',active+b'exec command'):
            with self.assertRaises(cfg.ConfigError):
                cfg.merge(data,digest,bad,applied=active)
        with self.assertRaises(cfg.ConfigError):
            cfg.merge(data,'0'*64,active,applied=active)
        self.assertEqual(cfg.merge(data,digest,active,applied=b'stale'),data)


if __name__ == '__main__':
    unittest.main()
