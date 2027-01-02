"""Session isolation / privacy tests, no upload, no browser or game."""
import io,json,os,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import issue_report as r
import report_files as files
import pipeline_trace


def unpack(info):
    with zipfile.ZipFile(io.BytesIO(r.archive(info))) as z:
        assert z.testzip() is None
        return {k:z.read(k).decode('utf8') for k in z.namelist()}


class Report(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        env=patch.dict(os.environ,TMP=tmp.name,TEMP=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.evidence=self.home/'evidence'
        self.evidence.mkdir()
        self.probe=self.evidence/'gpu-check-064.txt'
        self.session=self.evidence/'last-session-064-off.json'
        self.session.write_text('{"version":"0.6.4-beta","processed":555}')
        self.run1=r.Run(self.home,'0.6.4-beta',self.probe.name,'Steam',False,True)
        self.probe.write_text('GPU 0 | NVIDIA GeForce GTX 1080 Ti | PCI 10de:1b06 | Vulkan 1.4.312 | driver 2442362880 (582.78)\n'
            'RT_pipeline=1 AS=1 deferred=1 address=1 swapchain=1 ray_query=0 FP16=0 mesh_NV=0\n'
            'selected=GPU 0\nprofile=rt_off\npreflight=candidate\nsteam=PrivateName\n'
            'loader_signer=PrivateName\nprobe_reason=C:\\Users\\PrivateName\\Desktop\n')
        self.path=pipeline_trace.log_path(321,456)
        self.assertEqual(self.path.parent,self.home)
        self.path.write_text('startup begin id=1 tid=5 api=vkCreateDevice\nC:\\Users\\PrivateName\\Doom\n'
                             'startup end id=1 result=-4\nsteamid=PrivateName\nname@private.test\n'
                             'gfx end id=1 tid=4 phase=driver result=-8 us=109\n')
        (self.home/'doom-vk-901-221.log').write_text('present result=-999\n')

    def test_interruption(self):
        import time
        start=time.time_ns()-1000000000
        cpu=self.evidence/'cpu-064.json'
        freeze=self.evidence/'freeze-064.json'
        freeze.write_text(json.dumps(dict(version='0.6.4-beta',finished=False,session_start_ns=start,device_lost=dict(code=-4),user='PrivateName')))
        cpu.write_text(json.dumps(dict(session_start_ns=start-1)))
        d=r.previous(self.home,'0.6.4-beta')
        self.assertNotIn('_cpu',d)
        self.assertNotIn('user',d['_freeze'])
        cpu.write_text(json.dumps(dict(session_start_ns=start)))
        parts=unpack(r.previous(self.home,'0.6.4-beta'))
        self.assertIn('cpu.json',parts)
        self.assertIn('freeze.json',parts)
        self.assertIn('VK_ERROR_DEVICE_LOST',parts['system.txt'])
        self.assertIsNone(r.previous(self.home,'0.6.1'))
        freeze.write_text(json.dumps(dict(version='0.6.4-beta',finished=True,session_start_ns=start)))
        self.assertIsNone(r.previous(self.home,'0.6.4-beta'))

    def test_isolation(self):
        initial=unpack(self.run1.collect('in progress'))
        self.assertEqual(json.loads(initial['last-session.json']),dict(status='unavailable'))
        self.assertIn('No Vulkan log',initial['doom-vk.log'])
        self.run1.record('vk_log',(321,456))
        self.run1.record('running',(45,21,0))
        data=dict(version='0.6.4-beta',processed=81,phase='startup',profile=dict(present=0),
                  game_folder='PrivateName',graphics_pipelines=dict(incomplete_count=1,
                  incomplete=[dict(id=4,phase='driver',items=[dict(index=1,stages=[
                      dict(stage='vertex',final='0123abcd',entry='PrivateName')])])]),
                  vulkan_startup=dict(calls=dict(vkCreateDevice=1,PrivateName=4),
                      last_errors=[dict(api='vkCreateDevice',result=-4),dict(api='PrivateName',result=3)]))
        self.session.write_text(json.dumps(data))
        current=self.run1.collect('in progress')
        self.assertEqual(current['processed'],81)
        self.assertEqual(current['vk_errors'],[['vkCreateDevice',-4]])
        r.remember(self.home,current)
        self.probe.write_text('preflight=blocked')
        self.session.write_text('{"processed":9999}')
        restored=r.previous(self.home,'0.6.4-beta')
        self.assertEqual(current,restored)
        parts=unpack(restored)
        text='\n'.join(parts.values())
        for forbidden in ('PrivateName','@private.test','-999','9999',str(self.home),'_log','_events'):
            self.assertNotIn(forbidden,text)
        self.assertIn('RT_pipeline=1',parts['gpu-check.txt'])
        self.assertIn('startup end id=1 result=-4',parts['doom-vk.log'])
        self.assertIn('0123abcd',parts['last-session.json'])
        self.assertIn('stage=running',parts['launcher.log'])
        self.path.unlink()
        self.assertIn('unavailable',unpack(restored)['doom-vk.log'])

    def test_limit_and_malformed(self):
        self.run1.record('vk_log',(321,456))
        with self.path.open('ab') as stream:
            stream.write(b'x'*5_000_000+b'\npresent result=-4\n')
        self.session.write_text('{')
        parts=unpack(self.run1.collect('launcher error'))
        self.assertIn('middle omitted',parts['doom-vk.log'])
        self.assertIn('present result=-4',parts['doom-vk.log'])
        self.assertLess(len(parts['doom-vk.log']),2048)
        self.assertNotIn('555',parts['last-session.json'])
        self.assertIsNone(pipeline_trace.log_path('../path',1))
        self.assertIsNone(files.log_id([True,2]))
        self.assertEqual(files.error_code(RuntimeError('Direct launch ended early. PrivateName')),'direct_early_exit')

    def test_system_only(self):
        data={'version':'0.6.4-beta',**r.hardware(),**r.read_gpu(self.probe)}
        parts=unpack(data)
        self.assertEqual(len(parts),5)
        self.assertIn('582.78',parts['system.txt'])
        self.assertNotIn('PrivateName',''.join(parts.values()))
        self.assertNotIn('startup begin',parts['doom-vk.log'])


if __name__=='__main__':unittest.main()
