"""Catalog state, paging and version checks. Offline, using disposable settings."""
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import build_catalog as c


def row(tag):
    return {'tag_name':tag, 'draft':False, 'published_at':'2027-01-02', 'prerelease':True,
            'html_url':'https://invalid.example/download'}


class TestCatalog(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.cat=c.Catalog(self.home,'0.6.2')

    def test_paged(self):
        first=[row('v0.6.1') for _ in range(100)]
        second=[row('v0.6.10'),row('v0.6.2'),row('v0.6.10-beta.1'),row('cpu-lab-8'),
                row('cpu-lab-10'),row('rx5000-amd-lab-8'),row('freeze-lab-3'),row('amd-polaris-lab-1'),
                dict(row('v1.0.0'),draft=True),dict(row('cpu-lab-11'),published_at=None),None]
        with patch.object(c.updates,'releases',side_effect=[first,second]) as request:
            tags=c.fetch()
            self.assertEqual(request.call_args_list,[((1,100),),((2,100),)])
        self.assertEqual(tags['main'],['v0.6.10','v0.6.10-beta.1','v0.6.2','v0.6.1'])
        self.assertEqual(tags['cpu-lab'],['cpu-lab-10','cpu-lab-8'])
        self.assertTrue(all(tags.values()))
        self.assertEqual(c.page(tags['amd-polaris-lab'][0]),'https://github.com/MrKrut0y/DoomPascal/releases/tag/amd-polaris-lab-1')

    def test_invalid(self):
        for tag in [None,True,{},'cpu-lab-1?x','cpu-lab-01','cpu-lab-0','../cpu-lab-1','freeze-lab-9\n',
                    'https://example.org','custom-lab-4','v9.0.0/','rx5000-amd-lab-1234567890']:
            self.assertRaises(ValueError,c.page,tag)
        for response in (None, {}, [], [row('unknown')]):
            with patch.object(c.updates,'releases',return_value=response):
                self.assertRaises(ValueError,c.fetch)

    def test_persistent(self):
        a=self.cat
        a.replace(c.group(['v0.6.1','cpu-lab-8','freeze-lab-3']))
        a.follow('cpu-lab',True)
        a.follow('freeze-lab',True)
        self.assertFalse(a.pending())
        a=c.Catalog(self.home,'0.6.2')
        self.assertEqual(a.latest('cpu-lab'),'cpu-lab-8')
        a.replace(c.group(['v0.6.3-beta.1','cpu-lab-9','freeze-lab-3','rx5000-amd-lab-9']))
        self.assertEqual(a.pending(),['main','cpu-lab'])
        a=c.Catalog(self.home,'0.6.2')
        a.opened('cpu-lab-8')
        self.assertEqual(a.pending(),['main','cpu-lab'])
        a.opened('cpu-lab-9')
        self.assertFalse(c.Catalog(self.home,'0.6.3').pending())
        a.follow('main',False)
        self.assertFalse(a.pending())
        self.assertTrue(a.automatic())
        c.updates.set_enabled(self.home,False)
        self.assertFalse(c.Catalog(self.home,'0.6.2').automatic())
        c.updates.set_enabled(self.home,True)
        for key in ('cpu-lab','freeze-lab'):a.follow(key,False)
        self.assertFalse(c.Catalog(self.home,'0.6.2').automatic())

    def test_first_offline(self):
        self.cat.follow('amd-polaris-lab',True)
        a=c.Catalog(self.home,'0.6.2')
        a.replace(c.group(['amd-polaris-lab-1']))
        self.assertFalse(a.pending())
        a.replace(c.group(['amd-polaris-lab-2']))
        self.assertEqual(a.pending(),['amd-polaris-lab'])
        a.cache.write_text('broken')
        a.prefs.write_text('null')
        recovered=c.Catalog(self.home,'0.6.2')
        self.assertEqual(recovered.watching,{'main':None})
        self.assertFalse(recovered.pending())

    def test_hints(self):
        gpu=dict(gpu='AMD Radeon RX 580 Series',pci='1002:67df',avx2='no')
        self.assertEqual(c.suggestions(gpu,True),['cpu-lab','amd-polaris-lab'])
        self.assertEqual(c.suggestions(gpu,False),['amd-polaris-lab'])
        self.assertFalse(c.suggestions(dict(gpu,gpu='AMD Radeon RX 5700 XT',avx2='yes'),True))
        self.assertFalse(c.suggestions(dict(gpu,pci='10de:1b06',avx2='yes'),True))


if __name__=='__main__':unittest.main()
