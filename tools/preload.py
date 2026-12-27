"""Publish verified local SPIR-V pairs to the proxy for the lifetime of one game."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import mmap
import os
import re
import secrets
import struct

# Four little-endian DWORDs per header and record. See src/preload.hpp.
HEADER=struct.Struct('<4I')
MAGIC=0x33504344
CAP=192*1024*1024
MAX_COUNT=4096

def candidates(tr):
    size=HEADER.size
    entries=[]
    for sha,row in tr.known.items():
        if not re.fullmatch('[0-9a-f]{64}',sha) or row.get('version')!=tr.version:
            continue
        if row.get('validation')!='PASS':
            continue
        src=tr.cache/f'module-{sha}.spv'
        dst=tr.target/src.name
        expected=row['converted_sha256']
        try:
            a,b=src.stat().st_size,dst.stat().st_size
        except OSError:
            continue
        if not (20<=a<=4194304 and 20<=b<=8388608 and a%4==b%4==0):
            continue
        if size+a+b+HEADER.size>CAP:
            continue
        entries.append((src,dst,sha,expected,a,b))
        size+=a+b+HEADER.size
        if len(entries)==MAX_COUNT:
            break
    return entries,size

def fill(view,entries,size):
    offset=HEADER.size*(1+len(entries))
    count=0
    for src,dst,sha,expected,a,b in entries:
        try:
            raw=src.read_bytes()
            out=dst.read_bytes()
        except OSError:
            continue
        if len(raw)!=a or len(out)!=b or not raw.startswith(b'\x03\x02#\x07') or not out.startswith(b'\x03\x02#\x07'):
            continue
        if hashlib.sha256(raw).hexdigest()!=sha or hashlib.sha256(out).hexdigest()!=expected:
            continue
        HEADER.pack_into(view,(count+1)*16,offset,a,offset+a,b)
        view[offset:offset+a]=raw
        view[offset+a:offset+a+b]=out
        offset+=a+b
        count+=1
    HEADER.pack_into(view,0,MAGIC,size,count,0)
    return count

@contextmanager
def session(tr,enabled=True):
    locator=tr.queue/'memory-v3'
    locator.unlink(missing_ok=True)
    view=None
    count=0
    try:
        if enabled:
            try:
                entries,size=candidates(tr)
                if entries:
                    token=secrets.token_hex(16)
                    view=mmap.mmap(-1,size,tagname='Local\\DoomPascal3-'+token)
                    count=fill(view,entries,size)
                    if count:
                        # Publish only after all pairs have passed validation.
                        with locator.open('xb') as stream:
                            stream.write(token.encode('ascii')+struct.pack('<I',size))
            except (OSError,MemoryError,OverflowError,ValueError):
                count=0
        yield count,lambda:struct.unpack_from('<I',view,12)[0] if count else 0
    finally:
        if view is not None:
            view.close()
        locator.unlink(missing_ok=True)
