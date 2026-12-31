"""Compact Windows RT Off diagnostics. Only read the log identified by this session."""
import ctypes
import re
from collections import deque
from pathlib import Path

STAGES = {1: 'vertex', 2: 'tess_control', 4: 'tess_eval', 8: 'geometry',
          16: 'fragment', 64: 'task', 128: 'mesh'}


def summary(lines):
    # Resolve module IDs as each stage is read. Vulkan can reuse them later.
    modules, active = {}, {}
    recent = deque(maxlen=3)
    errors = deque(maxlen=3)
    counts = dict(started=0, returned=0, successful=0, failed=0, rejected=0,
                  other_results=0)
    malformed = 0
    serial = resumed = False
    for line in lines:
        if line.startswith('gfx-mode serial=1 '):
            serial = True
        if line.startswith('gfx-mode serial=0 '):
            resumed = True
        if not line.startswith(('gfx ', 'shader result=0 module=')):
            continue
        if not line.endswith('\n'):
            malformed += 1
            continue
        try:
            parts = line.split()
            if parts[0] == 'shader':
                row = dict(t.split('=', 1) for t in parts[1:])
                if not all(re.fullmatch('[a-f0-9]{8}', row[k]) for k in ('source', 'final')):
                    continue
                modules[row['device'], row['module']] = dict(source=row['source'], final=row['final'],
                                                             converted=bool(int(row['converted'])))
                continue
            event = parts[1]
            row = dict(t.split('=', 1) for t in parts[2:])
            call = int(row['id'])
            if event == 'begin':
                counts['started'] += 1
                active[call] = (row['device'], dict(id=call, thread=int(row['tid']), batch=int(row['n']),
                                                   cache=bool(int(row['cache'])), phase='proxy', items=[]))
                continue
            device, entry = active[call]
            items = entry['items']
            if event == 'item':
                if len(items) < 4:
                    items.append(dict(index=int(row['index']), flags=int(row['flags']), stages=[],
                                      subpass=int(row['subpass']), next_type=int(row['next']),
                                      render_pass=bool(int(row['pass'], 16))))
            elif event in ('stage', 'raster'):
                index = int(row['index'])
                if not 0 <= index < len(items):
                    continue
                if event == 'raster':
                    items[index]['raster'] = {k: int(row[k]) for k in ('polygon','cull','front','discard')}
                elif len(items[index]['stages']) < 8:
                    bit = int(row['stage'])
                    stage = dict(stage=STAGES.get(bit, bit), flags=int(row['flags']),
                                 specialization_count=int(row['constants']), specialization_bytes=int(row['bytes']))
                    if int(row['module'], 16):
                        stage.update(modules.get((device,row['module']), {}))
                    elif re.fullmatch('[a-f0-9]{8}', row['inline']):
                        stage['inline'] = row['inline']
                    items[index]['stages'].append(stage)
            elif event == 'wait':
                entry['phase'] = 'waiting'
            elif event == 'driver':
                entry['phase'] = 'driver'
            elif event == 'end':
                phase = row['phase']
                if phase not in ('driver', 'invalid_stage', 'rejected_shader'):
                    raise ValueError
                result = int(row['result'])
                entry.update(phase=phase, result=result, us=int(row['us']))
                if phase == 'driver':
                    counts['returned'] += 1
                    counts['successful' if result == 0 else 'failed' if result < 0 else 'other_results'] += 1
                else:
                    counts['rejected'] += 1
                if result != 0:
                    errors.append(entry)
                recent.append(entry)
                del active[call]
        except (IndexError, KeyError, ValueError):
            malformed += 1
    # Several driver calls may be in flight when a different thread crashes.
    pending = [entry for _, entry in active.values()]
    return dict(**counts, startup_serial=serial, parallel_resumed=resumed,
                incomplete_count=len(pending), incomplete=pending[-8:],
                recent=list(recent), last_nonzero=list(errors), malformed_lines=malformed)


class Startup:
    """Only copy Vulkan names, counters, IDs and numeric results into the JSON."""
    def __init__(self):
        self.calls = {}
        self.pending = {}
        self.recent = deque(maxlen=12)
        self.errors = deque(maxlen=6)
        self.malformed = 0
        self.limited = self.presented = False
        self.conversions = {}
        self.finished = self.failed = 0
        self.missing = {}
        self.vrs = dict(fallback_returned=False,default_called=False,other_called=False)
        self.more_missing = False
        self.out_of_date = self.recreated = 0
        self.awaiting_swapchain = self.rx_format = False

    def read(self, stream):
        for line in stream:
            if line.strip()=='present result=-1000001004':
                self.out_of_date+=1
                self.awaiting_swapchain=True
            elif self.awaiting_swapchain and line.startswith('swapchain ') and ' result=0 ' in line:
                self.recreated+=1
                self.awaiting_swapchain=False
            elif line.startswith('rx5000 fmt91 adjusted=1 game=1'):
                self.rx_format=True
            if line.startswith('device missing '):
                name=line[15:].strip()
                if re.fullmatch(r'vk[A-Za-z0-9_]{1,100}',name):
                    if len(self.missing)<128 or name in self.missing:
                        self.missing[name]=self.missing.get(name,0)+1
                    else:self.more_missing=True
                continue
            if line.startswith('vrs '):
                device=re.fullmatch(r'vrs device pci=([a-f0-9]{4}:[a-f0-9]{4}) advertised=([01]) fixed=([01])\n',line)
                if device:
                    self.vrs.update(pci=device[1],advertised=device[2]=='1',fixed=device[3]=='1')
                elif line=='vrs lookup fixed=1\n':self.vrs['fallback_returned']=True
                elif line=='vrs call default=1\n':self.vrs['default_called']=True
                elif line=='vrs call default=0\n':self.vrs['other_called']=True
                continue
            if line.startswith('conversion '):
                m = re.fullmatch(r'conversion (begin|driver|failed|end) tid=(\d{1,10}) source=([0-9a-f]{8})(?: result=(-?\d{1,10}))?\n',line)
                if not m:
                    self.malformed += 1
                    continue
                phase,tid,source,result=m.groups()
                key=(int(tid),source)
                if phase in ('begin','driver'):
                    self.conversions[key]=dict(thread=int(tid),source=source,
                                               phase='translation' if phase=='begin' else 'driver')
                else:
                    self.conversions.pop(key,None)
                    if phase=='failed' or result!='0':self.failed+=1
                    else:self.finished+=1
                continue
            if not line.startswith('startup '):
                yield line
                continue
            if line == 'startup limit\n':
                self.limited = True
                continue
            m = re.fullmatch(r'startup begin id=(\d{1,6}) tid=(\d{1,10}) api=(vk[A-Za-z0-9]{1,90})\n',line)
            if m:
                key,tid,api = int(m[1]),int(m[2]),m[3]
                if key in self.pending or not 0 < key <= 24576:
                    self.malformed += 1
                    continue
                self.pending[key] = dict(id=key,thread=tid,api=api)
                self.calls[api] = self.calls.get(api,0)+1
                continue
            m = re.fullmatch(r'startup end id=(\d{1,6}) result=(-?\d{1,10})\n',line)
            if not m or int(m[1]) not in self.pending:
                self.malformed += 1
                continue
            item = self.pending.pop(int(m[1]))
            item['result'] = int(m[2])
            self.recent.append(item)
            if item['result'] < 0:
                self.errors.append(item)
            if item['api']=='vkQueuePresentKHR' and item['result'] in (0,1000001003):
                self.presented = True

    def finish(self):
        return dict(calls=self.calls, first_present=self.presented, truncated=self.limited,
                    device_commands=dict(out_of_date=self.out_of_date,recreated=self.recreated,
                        rx5000_format91=self.rx_format,unresolved=self.missing,more_unresolved=self.more_missing,fragment_shading_rate=self.vrs),
                    shader_conversions=dict(created=self.finished,failed=self.failed,
                        pending_count=len(self.conversions),pending=list(self.conversions.values())[-8:]),
                    incomplete_count=len(self.pending), incomplete=list(self.pending.values())[-8:],
                    recent=list(self.recent), last_errors=list(self.errors), malformed_lines=self.malformed)


def log_path(pid, tick):
    if type(pid) is not int or type(tick) is not int or not (0 < pid < 2**32 and 0 < tick < 2**64):
        return None
    root = ctypes.create_unicode_buffer(261)
    if 0 < ctypes.windll.kernel32.GetTempPathW(len(root), root) < len(root):
        return Path(root.value) / f'doom-vk-{pid}-{tick}.log'


def report(pid, tick, startup=None):
    if not pid or not tick:
        return {'status': 'no_graphics_log'}
    try:
        path = log_path(pid,tick)
        if path is None:
            return {'status': 'temp_unavailable'}
        if path.is_symlink() or not path.is_file():
            return {'status': 'log_unavailable'}
        with path.open('r', encoding='ascii', errors='replace') as stream:
            if startup is None:
                return summary(stream)
            trace = Startup()
            graphics = summary(trace.read(stream))
            startup.update(trace.finish())
            return graphics
    except Exception:
        # Diagnostics must never prevent publishing the session report or rollback.
        return {'status': 'log_unavailable'}
