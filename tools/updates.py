"""Optional release notifications for the Windows menu. Never fetch assets."""
import json
import re
import threading
from pathlib import Path

REPO = 'MrKrut0y/DoomPascal'
DISABLED = 'updates.disabled'
LIMIT = 2 * 1024 * 1024
NUMBER = r'(0|[1-9][0-9]{0,8})'
TAG = re.compile(r'v' + r'\.'.join([NUMBER]*3) + r'(?:-([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*))?')


def version(tag):
    """Numeric release order. A final release supersedes its prereleases."""
    if not isinstance(tag,str) or len(tag)>96:
        return None
    match=TAG.fullmatch(tag)
    if not match:
        return None
    major,minor,patch,suffix=match.groups()
    parts=[]
    if suffix:
        for part in suffix.split('.'):
            if part.isdigit():
                if len(part)>1 and part.startswith('0'):
                    return None
                parts.append((0,int(part)))
            else:
                parts.append((1,part))
    return int(major),int(minor),int(patch),not suffix,tuple(parts)


def latest(rows):
    if not isinstance(rows,list):
        raise ValueError('Expected a list of releases')
    # A GitHub prerelease may use an ordinary vX.Y.Z tag.
    tags=(row.get('tag_name') for row in rows
          if isinstance(row,dict) and row.get('draft') is False and row.get('published_at'))
    return max((tag for tag in tags if version(tag)),key=version,default=None)


def releases(page=1, size=30):
    # No credentials, identifiers, local data or redirects to other hosts.
    from http.client import HTTPSConnection
    conn=HTTPSConnection('api.github.com',timeout=4)
    try:
        path='/repos/'+REPO+'/releases?per_page='+str(size)
        if page>1:path+='&page='+str(page)
        conn.request('GET',path,
                     headers={'Accept':'application/vnd.github+json','User-Agent':'DoomPascal'})
        with conn.getresponse() as response:
            if response.status!=200:
                raise OSError('Release list unavailable')
            data=response.read(LIMIT+1)
            if len(data)>LIMIT:
                raise ValueError('Oversized response')
            return json.loads(data)
    finally:
        conn.close()


def fetch():
    return latest(releases())


def release_page(tag):
    # Never open a URL supplied by the server.
    if not version(tag):
        raise ValueError('Invalid release tag')
    return 'https://github.com/'+REPO+'/releases/tag/'+tag


def set_enabled(home,enabled):
    flag=home/DISABLED
    if enabled:
        flag.unlink(missing_ok=True)
    else:
        home.mkdir(exist_ok=True,parents=True)
        flag.touch(exist_ok=True)


def check(home,current):
    if (home/DISABLED).exists():
        return None
    tag=fetch()
    candidate=version(tag)
    installed=version('v'+current)
    if candidate and installed and candidate>installed and not (home/DISABLED).exists():
        return tag
    return None


class Check(threading.Thread):
    def __init__(self,home,current):
        super().__init__(name='DoomPascal updates',daemon=True)
        self.home=Path(home)
        self.current=current
        self.tag=None

    def run(self):
        try:
            self.tag=check(self.home,self.current)
        except Exception:
            # A network, TLS, disk or parsing failure must not affect the game.
            self.tag=None
