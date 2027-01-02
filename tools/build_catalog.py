"""Read-only release browser for the Windows launcher. No external URLs from release metadata."""
import json
import re
import tempfile
from pathlib import Path
import updates

SERIES = ('main','beta')
RELEASES = 'https://github.com/' + updates.REPO + '/releases'


def identify(tag):
    if not isinstance(tag, str) or len(tag) > 96:
        return None
    version = updates.version(tag)
    if version:
        return ('main' if version[3] else 'beta'), version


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
        self.installed = updates.version('v' + current)
        self.prefs = self.home / 'channel-watch.json'
        self.cache = self.home / 'build-list.json'
        tags = read(self.cache, [])
        self.tags = group(tags if isinstance(tags, list) else [])
        stored = read(self.prefs, None)
        self.watching = {'main': None, 'beta': None}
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

    def _persist(self, state):
        save(self.prefs, state)
        self.watching = state

    def follow(self, key, enabled):
        if key not in SERIES:
            raise ValueError('Unknown series')
        state = self.watching.copy()
        if enabled:
            state[key] = None
        else:
            state.pop(key, None)
        self._persist(state)

    def pending(self):
        result = []
        for key in SERIES:
            tag = self.latest(key)
            if not tag or key not in self.watching:
                continue
            if identify(tag)[1] > self.installed:
                result.append(key)
        return result
