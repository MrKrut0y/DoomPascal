"""Validate the numeric launcher settings for Steam build 27066359."""
import codecs
import hashlib
import re

LIMIT = 64 * 1024
NVIDIA = b'rgl_minNvidiaDriverVersion'
EXACT = b'rgl_driverMustBeExactMatch'
HAGS = b'rgl_showHAGSStartupWarning'
OPTIONAL_FLAGS = {HAGS, b'rgl_validateLayers'}
FLAGS = OPTIONAL_FLAGS | {EXACT, b'rgl_showOBSWarning', b'rgl_showAMDStartupWarning',
                          b'rgl_showIntelStartupWarning', b'rgl_showNvidiaStartupWarning'}
VERSIONS = {NVIDIA, b'rgl_minIntelDriverMajorVersion', b'rgl_minIntelDriverMinorVersion'}
VERSIONS.update(b'rgl_minAMDDriver' + part + b'Version' + suffix
                for part in (b'Major', b'Minor', b'Patch')
                for suffix in (b'', b'Win7', b'Win8'))
ALLOWED = FLAGS | VERSIONS
REQUIRED = ALLOWED - OPTIONAL_FLAGS
SETTING = re.compile(rb'[ \t]*(rgl_[a-zA-Z0-9]+)[ \t]+("?)([0-9]{1,6})\2[ \t]*')


class ConfigError(RuntimeError):
    def __init__(self, en, ru, detail=''):
        self.en, self.ru = en + detail, ru + detail
        super().__init__('launcher.cfg: ' + self.en)


def prepare(data, patch, *, nvidia_version=None):
    """Return the original bytes or a reversible edit of the two NVIDIA settings."""
    if len(data) > LIMIT:
        raise ConfigError('file too large', 'слишком большой файл')
    if re.search(rb'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|\r(?!\n)', data):
        raise ConfigError('unsupported encoding or control characters',
                          'неподдерживаемая кодировка или управляющие символы')
    body = data.removeprefix(codecs.BOM_UTF8)
    lines = body.splitlines(keepends=True)
    found = {}
    for index, line in enumerate(lines):
        # Only parse assignments. Never rewrite commented examples or normalize bytes.
        code = line.rstrip(b'\r\n').partition(b'//')[0]
        if not code.strip() or code.lstrip().startswith(b'#'):
            continue
        match = SETTING.fullmatch(code)
        if not match or match[1] not in ALLOWED:
            raise ConfigError('unsupported setting or syntax on line ',
                              'неизвестный параметр или ошибка в строке ', str(index + 1))
        key = match[1]
        if key in found:
            raise ConfigError('duplicate setting ', 'параметр указан дважды ', key.decode())
        value = int(match[3])
        if key in FLAGS and match[3] not in (b'0', b'1'):
            raise ConfigError('expected 0 or 1 for ', 'ожидается 0 или 1 для ', key.decode())
        found[key] = (value, index, match.span(3))

    missing = REQUIRED - found.keys()
    if missing:
        raise ConfigError('missing required setting ', 'нет обязательного параметра ',
                          min(missing).decode())
    if not patch:
        return data
    # Never lower an unfamiliar higher driver requirement or change exact-match policy.
    if found[EXACT][0] or found[NVIDIA][0] > 59636:
        raise ConfigError('unsupported NVIDIA driver requirement',
                          'неподдерживаемое требование к драйверу NVIDIA')
    # Cap only the temporary Steam requirement, never increase a lower one.
    target_driver=58278
    if type(nvidia_version) is int and 10000<=nvidia_version<target_driver:
        target_driver=nvidia_version
    for key, target in ((NVIDIA, target_driver), (HAGS, 0)):
        if key in found:
            value, index, (start, end) = found[key]
            if value > target:
                lines[index] = lines[index][:start] + str(target).encode() + lines[index][end:]
    result = data[:len(data) - len(body)] + b''.join(lines)
    if HAGS not in found:
        newline = b'\r\n' if b'\r\n' in body else b'\n'
        if not result.endswith(b'\n'):
            result += newline
        result += HAGS + b' 0' + newline
    return result


def read(path, patch, *, nvidia_version=None):
    if not path.is_file():
        raise ConfigError('file missing. Verify game files in Steam.',
                          'файл отсутствует. Проверьте целостность файлов в Steam.')
    with path.open('rb') as f:
        original = f.read(LIMIT + 1)
    try:
        return original, prepare(original, patch, nvidia_version=nvidia_version)
    except ConfigError as exc:
        if len(original) > LIMIT:
            raise
        # Make reports comparable without printing the contents or the install path.
        tag = '\nSHA-256: ' + hashlib.sha256(original).hexdigest()
        raise ConfigError(exc.en, exc.ru, tag) from exc
