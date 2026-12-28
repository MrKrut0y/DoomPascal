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
    for line in lines:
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
    return dict(**counts, incomplete_count=len(pending), incomplete=pending[-8:],
                recent=list(recent), last_nonzero=list(errors), malformed_lines=malformed)


def report(pid, tick):
    if not pid or not tick:
        return {'status': 'no_graphics_log'}
    try:
        root = ctypes.create_unicode_buffer(261)
        if not 0 < ctypes.windll.kernel32.GetTempPathW(len(root), root) < len(root):
            return {'status': 'temp_unavailable'}
        path = Path(root.value) / f'doom-vk-{pid}-{tick}.log'
        if path.is_symlink() or not path.is_file():
            return {'status': 'log_unavailable'}
        with path.open('r', encoding='ascii', errors='replace') as stream:
            return summary(stream)
    except Exception:
        # Diagnostics must never prevent publishing the session report or rollback.
        return {'status': 'log_unavailable'}
