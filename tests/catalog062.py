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
        self.assertEqual(tags['main'],['v0.6.10','v0.6.2','v0.6.1'])
        self.assertEqual(tags['beta'],['v0.6.10-beta.1'])
        self.assertTrue(all(tags.values()))
        self.assertEqual(c.page(tags['beta'][0]),'https://github.com/MrKrut0y/DoomPascal/releases/tag/v0.6.10-beta.1')

    def test_invalid(self):
        for tag in [None,True,{},'cpu-lab-1?x','cpu-lab-01','cpu-lab-0','../cpu-lab-1','freeze-lab-9\n',
                    'https://example.org','custom-lab-4','v9.0.0/','rx5000-amd-lab-1234567890']:
            self.assertRaises(ValueError,c.page,tag)
        for response in (None, {}, [], [row('unknown')]):
            with patch.object(c.updates,'releases',return_value=response):
                self.assertRaises(ValueError,c.fetch)

    def test_persistent(self):
        a=self.cat
        a.replace(c.group(['v0.6.2','v0.6.3-beta','cpu-lab-10','freeze-lab-3']))
        self.assertEqual(a.pending(),['beta'])
        a.follow('beta',False)
        self.assertFalse(c.Catalog(self.home,'0.6.2').pending())
        a.follow('beta',True)
        b=c.Catalog(self.home,'0.6.3-beta')
        self.assertFalse(b.pending())
        b.replace(c.group(['v0.6.3','v0.6.3-beta.2']))
        self.assertEqual(b.pending(),['main','beta'])
        b.cache.write_text('broken')
        b.prefs.write_text('null')
        recovered=c.Catalog(self.home,'0.6.2')
        self.assertEqual(recovered.watching,{'main':None,'beta':None})
        self.assertFalse(recovered.pending())

if __name__=='__main__':unittest.main()
