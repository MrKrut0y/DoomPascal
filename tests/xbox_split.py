"""Xbox registration and game files on different volumes. No real game required."""
from contextlib import ExitStack
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import installations as loc
import xbox_game as x

FULL='BethesdaSoftworks.ProjectTitan_1.13.71.0_x64_WW_3275kfvn8vcwc'
APP=x.FAMILY+'!Game'
CONFIG="""<Game xmlns="urn:test" configVersion="1">
<Identity Name="BethesdaSoftworks.ProjectTitan" Publisher="CN=Test" Version="1.13.71.0"/>
<ExecutableList><Executable Id="Game" Name="DOOMTheDarkAges.exe"/></ExecutableList></Game>"""

def reject(call,reason):
    try:call()
    except RuntimeError as e:assert str(e)==reason,str(e)
    else:raise AssertionError(reason)

def test(tmp):
    # Exercise the native publisher derivation with a publicly known Windows identity.
    publisher='CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US'
    assert x._family('Microsoft.WindowsCalculator',publisher)=='Microsoft.WindowsCalculator_8wekyb3d8bbwe'
    system,other=tmp/'C',tmp/'D'
    stub=system/'Program Files/WindowsApps'/FULL
    stub.mkdir(parents=True)
    game=other/'XboxGames/DOOM- The Dark Ages/Content'
    (game/'base').mkdir(parents=True)
    for name in ('common.resources','core.resources'):(game/'base'/name).touch()
    (game/loc.EXE).touch()
    config=game/'MicrosoftGame.config'
    config.write_text(CONFIG)
    pkg=x.Package(FULL,APP,game)
    original=x._family
    def family(name,publisher):
        if name=='BethesdaSoftworks.ProjectTitan' and publisher=='CN=Test':return x.FAMILY
        return original(name,publisher)
    with ExitStack() as stack:
        def mock(obj,name,**kwargs):return stack.enter_context(patch.object(obj,name,**kwargs))
        mock(loc,'steam_games',return_value=[])
        drives=mock(loc,'fixed_roots',return_value=[system,other])
        packages=mock(x,'_packages',return_value=[FULL])
        paths=mock(x,'_paths',return_value=[stub])
        apps=mock(x,'_apps',return_value=[APP])
        mock(x,'_family',side_effect=family)
        assert loc.find()==loc.find('xbox')==loc.selection(game.parent)==loc.selection(game)==(pkg,game)
        assert drives.called
        file_check=loc.valid_file
        def deny_stub(path):
            if path.is_relative_to(stub):raise PermissionError(13,'Protected WindowsApps')
            return file_check(path)
        with patch.object(loc,'valid_file',side_effect=deny_stub):
            assert loc.find('xbox')==(pkg,game)
        paths.return_value=[]
        assert x.identify(required=True)==pkg
        paths.return_value=[stub]
        apps.return_value=[APP,x.FAMILY+'!Tools']
        assert x.identify()==pkg
        apps.return_value=[x.FAMILY+'!Tools']
        reject(lambda:loc.selection(game),x.CONTENT_MISSING)
        apps.return_value=[APP]
        for invalid in ('Other_1.13.71.0_x64_WW_3275kfvn8vcwc',FULL.replace('_WW_','_FR_'),
                        FULL.replace('_x64','_x86'),FULL+'1',FULL.replace('71.0','71')):
            packages.return_value=[invalid]
            reject(lambda:loc.find('xbox'),x.MISSING)
        packages.return_value=[]
        reject(lambda:loc.selection(game),x.MISSING)
        packages.return_value=[FULL]
        for bad in ('<',CONFIG.replace('Titan','Other'),CONFIG.replace('CN=Test','CN=Other'),
                    CONFIG.replace('1.13','1.14'),CONFIG.replace('Id="Game"','Id="Tools"'),
                    CONFIG.replace(loc.EXE,'other.exe'),'<!DOCTYPE Game>'+CONFIG,' '*262145+CONFIG):
            config.write_text(bad)
            reject(lambda:loc.selection(game),x.CONTENT_MISSING)
            reject(lambda:x.verify(pkg,game),x.CHANGED)
        config.write_text(CONFIG)
        other_game=system/'XboxGames/DOOM The Dark Ages/Content'
        shutil.copytree(game,other_game)
        reject(lambda:loc.find('xbox'),x.AMBIGUOUS)
        assert loc.selection(game)==(pkg,game)
        paths.return_value=[stub,game,game.parent]
        assert loc.find('xbox')==(pkg,game)
        reject(lambda:loc.selection(other_game),x.CONTENT_MISSING)
        custom=other/'My games/Example/Content'
        shutil.copytree(game,custom)
        paths.return_value=[stub]
        assert loc.selection(custom)==(x.Package(FULL,APP,custom),custom)
        (custom/'base/core.resources').unlink()
        reject(lambda:loc.selection(custom),x.CONTENT_MISSING)
        drives.return_value=[other]
        config.unlink()
        reject(lambda:loc.selection(game),x.CONTENT_MISSING)
        reject(lambda:loc.find('xbox'),x.CONTENT_MISSING)
        paths.return_value=[stub,game]
        assert loc.find('xbox')==(pkg,game)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:test(Path(d).resolve())
    print('PASS Xbox split: WW, C/D, external paths, custom folder, publisher, version, app, ambiguous and changed installations')
