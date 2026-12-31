"""Read-only release browser for the Windows launcher. No external URLs from release metadata."""
import json
import re
import tempfile
from pathlib import Path
import updates
import lab_runtime as lab

LABS = ('rx5000-amd-lab', 'amd-polaris-lab', 'cpu-lab', 'freeze-lab')
SERIES = ('main', *LABS)
LAB_TAG = re.compile('(' + '|'.join(LABS) + r')-([1-9][0-9]{0,8})')
RELEASES = 'https://github.com/' + updates.REPO + '/releases'


def identify(tag):
    if not isinstance(tag, str) or len(tag) > 96:
        return None
    match = LAB_TAG.fullmatch(tag)
    if match:
        return match[1], int(match[2])
    version = updates.version(tag)
    if version:
        return 'main', version


def page(tag):
    if not identify(tag):
        raise ValueError('Unknown release')
    return RELEASES + '/tag/' + tag


def group(tags):
    buckets = {key: {} for key in SERIES}
    for tag in tags:
        parsed = identify(tag)
        if parsed:
            key, number = parsed
            buckets[key][tag] = number
    return {key: sorted(items, key=items.get, reverse=True) for key, items in buckets.items()}


def fetch():
    tags = []
    # Most installations need one request. Also look beyond the first page for older Labs.
    for index in range(1, 6):
        rows = updates.releases(index, 100)
        if not isinstance(rows, list) or len(rows) > 100:
            raise ValueError('Unexpected release response')
        tags.extend(row.get('tag_name') for row in rows
                    if isinstance(row, dict) and row.get('draft') is False and row.get('published_at'))
        if len(rows) < 100:
            break
    if not any(map(identify, tags)):
        raise ValueError('No published builds')
    return group(tags)


def suggestions(gpu, avx):
    # These are local hints, not compatibility guarantees. No hardware details leave the PC.
    result = []
    if gpu.get('avx2') == 'no' and avx:
        result.append('cpu-lab')
    if gpu.get('pci', '').startswith('1002:') and re.search(r'\bRX\s*(470|480|570|580)\b', gpu.get('gpu', ''), re.I):
        result.append('amd-polaris-lab')
    return result


def read(path, default):
    try:
        with path.open('rb') as f:
            return json.loads(f.read(65536))
    except (OSError, ValueError, RecursionError):
        return default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(json.dumps(data).encode('ascii'))
    try:
        Path(tmp.name).replace(path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class Catalog:
    def __init__(self, home, current):
        self.home = Path(home)
        self.installed = lab.NUMBER
        self.prefs = self.home / ('watch-'+lab.SERIES+'.json')
        self.cache = self.home / 'build-list.json'
        tags = read(self.cache, [])
        self.tags = group(tags if isinstance(tags, list) else [])
        stored = read(self.prefs, None)
        self.watching = {lab.SERIES: lab.TAG}
        if isinstance(stored, dict):
            self.watching = {}
            for key, tag in stored.items():
                parsed = identify(tag)
                if key in SERIES and (tag is None or (parsed and parsed[0] == key)):
                    self.watching[key] = tag

    def automatic(self):
        return bool(self.watching) and not (self.home / updates.DISABLED).exists()

    def latest(self, key):
        return self.tags[key][0] if self.tags[key] else None

    def replace(self, tags):
        self.tags = tags
        save(self.cache, [tag for series in tags.values() for tag in series])
        # A first successful check establishes a baseline for subscriptions made offline.
        initial = {k: self.latest(k) for k, seen in self.watching.items()
                   if k != lab.SERIES and seen is None and self.latest(k)}
        if initial:
            self._persist({**self.watching, **initial})

    def _persist(self, state):
        save(self.prefs, state)
        self.watching = state

    def follow(self, key, enabled):
        if key not in SERIES:
            raise ValueError('Unknown series')
        state = self.watching.copy()
        if enabled:
            state[key] = lab.TAG if key == lab.SERIES else self.latest(key)
        else:
            state.pop(key, None)
        self._persist(state)

    def opened(self, tag):
        key, number = identify(tag)
        if key != lab.SERIES and key in self.watching and tag == self.latest(key):
            old = self.watching[key]
            if old is None or identify(old)[1] < number:
                self._persist({**self.watching, key: tag})

    def pending(self):
        result = []
        for key in SERIES:
            tag = self.latest(key)
            if not tag or key not in self.watching:
                continue
            seen = self.watching[key]
            base = self.installed if key == lab.SERIES else identify(seen)[1] if seen else None
            if base is not None and identify(tag)[1] > base:
                result.append(key)
        return result
