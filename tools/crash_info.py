"""Local, opt-in game crash metadata. Never export paths, addresses or dump bytes."""
import ctypes as c
import os
from pathlib import Path
import re
import struct
import time

GAME = 'doomthedarkages.exe'


def failure(code, module, source):
    if not 0 < code <= 0xffffffff:
        return None
    data = dict(source=source, exception=f'0x{code:08X}')
    name = str(module).replace('\\','/').rsplit('/',1)[-1]
    if re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.+-]{0,90}\.(?:exe|dll|asi)',name,re.I):
        data['module'] = name
    return data


def application_error(nodes, pid):
    """Match the crashed PID in EventData, never the logging provider's PID."""
    if not pid:
        return None
    fields = {d.get('Name'):d.text for d in nodes}
    if len(nodes)>=9 and not any(d.get('Name') for d in nodes):
        fields = dict(AppName=nodes[0].text, ModuleName=nodes[3].text,
                      ExceptionCode=nodes[6].text, ProcessId=nodes[8].text)
    if (fields.get('AppName') or '').lower()!=GAME:
        return None
    try:
        if int(fields['ProcessId'],0)!=pid:
            return None
        return failure(int(fields['ExceptionCode'],16),fields.get('ModuleName'),'event1000')
    except (ValueError,TypeError,KeyError):
        return None


def minidump(file,pid,started,ended):
    """Read only the header, stream directory, process ID, exception and module metadata."""
    length=os.fstat(file.fileno()).st_size
    def read(offset,n):
        if offset<0 or offset+n>length or n>65536:
            raise ValueError('invalid range')
        file.seek(offset)
        data=file.read(n)
        if len(data)!=n:
            raise ValueError('incomplete file')
        return data
    def unpack(fmt,offset):
        return struct.unpack(fmt,read(offset,struct.calcsize(fmt)))
    sig,version,count,directory,_,stamp=unpack('<4s5I',0)
    if (not pid or sig!=b'MDMP' or version&65535!=0xa793 or count>128
            or not int(started)<=stamp<=int(ended)):
        return None
    streams={}
    for i in range(count):
        kind,size,offset=unpack('<III',directory+12*i)
        if kind in (4,6,15):
            if kind in streams or offset+size>length:
                return None
            streams[kind]=(offset,size)
    if set(streams)!={4,6,15}:
        return None
    misc,misc_size=streams[15]
    exc,exc_size=streams[6]
    modules,mod_size=streams[4]
    if misc_size<12 or exc_size<32 or mod_size<4:
        return None
    size,flags,process=unpack('<III',misc)
    if not 12<=size<=misc_size or not flags&1 or process!=pid:
        return None
    code,_,_,address=unpack('<IIQQ',exc+8)
    total,=unpack('<I',modules)
    if not 1<=total<=2048 or 4+108*total>mod_size:
        return None
    def module_name(rva):
        n,=unpack('<I',rva)
        if n>4096 or n%2:
            return ''
        return read(rva+4,n).decode('utf-16-le').replace('\\','/').rsplit('/',1)[-1]
    image=False
    name=''
    for i in range(total):
        base,span,_,_,rva=unpack('<QIIII',modules+4+108*i)
        if i==0:
            image=module_name(rva).lower()==GAME
            if not image:
                return None
        if base<=address<base+span:
            name=module_name(rva)
            break
    return failure(code,name,'bugsplat') if image else None


def recent_dump(pid,started):
    if not pid or not os.getenv('TEMP'):
        return None
    folder=Path(os.environ['TEMP'])
    if not folder.is_absolute():
        return None
    end=time.time()
    # Restrict to freshly created local BugSplat files, without recursing.
    try:
        matches=[]
        for path in folder.glob('TitanSteam*.dmp'):
            if not re.fullmatch(r'TitanSteam[A-Za-z0-9_-]{1,48}\.dmp',path.name,re.I):
                continue
            st=path.lstat()
            if (started<=st.st_mtime<=end and st.st_size>=32 and
                    not getattr(st,'st_file_attributes',0)&0x400):
                matches.append((st.st_mtime,path))
    except OSError:
        return None
    for _,path in sorted(matches,reverse=True)[:4]:
        try:
            with path.open('rb',buffering=0) as file:
                data=minidump(file,pid,started,end)
            if data:
                return data
        except (OSError,ValueError,struct.error):
            continue
    return None


class GameExit:
    """Hold only a query handle to the current game. Exit status is not an exception."""
    def __init__(self):
        self.pid=0
        self.handle=None
        self.k=c.WinDLL('kernel32')
        self.k.OpenProcess.restype=c.c_void_p

    def observe(self,pid):
        if not pid or self.pid==pid:
            return
        self.close()
        h=c.c_void_p(self.k.OpenProcess(0x1000,False,pid))
        if not h:
            return
        buf=c.create_unicode_buffer(2048)
        size=c.c_uint(len(buf))
        if self.k.QueryFullProcessImageNameW(h,0,buf,c.byref(size)) and Path(buf.value).name.lower()==GAME:
            self.handle=h
            self.pid=pid
        else:
            self.k.CloseHandle(h)

    def result(self,pid):
        status=c.c_uint()
        if (self.handle and pid==self.pid and self.k.GetExitCodeProcess(self.handle,c.byref(status))
                and status.value!=259):
            return f'0x{status.value:08X}'
        return None

    def close(self):
        if self.handle:
            self.k.CloseHandle(self.handle)
        self.handle=None
        self.pid=0
