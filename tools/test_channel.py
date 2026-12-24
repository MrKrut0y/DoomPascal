"""Exercise channel on the first fragment module encountered after the RT batch."""
from pathlib import Path
import sys,subprocess,time
file=next(Path('logs/batch').glob('*-aabfab81.spv'))
worker=subprocess.Popen([sys.executable,'-u','tools/translate.py','--limit','1','--seconds','15'],stdout=subprocess.PIPE,text=True)
assert worker.stdout.readline().startswith('ready')
subprocess.run(['build/channel-test.exe',file,Path('build/batch')/file.name],check=True)
assert worker.wait(timeout=10)==0
