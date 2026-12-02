"""Mirror one API13 BMR manifest, resolving GitHub asset IDs without changing binaries."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import urllib.request
import zipfile

UPSTREAM = 'https://raw.githubusercontent.com/ffxiv-tc-port/DalamudPluginsTC/main/repo.json'
NAME = 'BossModReborn'
API_PREFIX = 'https://api.github.com/repos/ffxiv-tc-port/DalamudPluginsTC/releases/assets/'
DIRECT_PREFIX = 'https://github.com/ffxiv-tc-port/DalamudPluginsTC/releases/download/'
FIELDS = ('DownloadLinkInstall', 'DownloadLinkUpdate')
MINIMUM = (7, 30, 0, 105)


def get(url, accept):
    headers = {'User-Agent': 'BMR-TC-Repo', 'Accept': accept}
    token = os.environ.get('GITHUB_TOKEN')
    if token and url.startswith(API_PREFIX):
        headers['Authorization'] = 'Bearer ' + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
        return response.read()


def version(value):
    if not re.fullmatch(r'\d+\.\d+\.\d+\.\d+', value):
        raise ValueError(f'Unexpected version: {value}')
    return tuple(map(int, value.split('.')))


def verify_zip(data, manifest, digest):
    if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest or ''):
        raise ValueError('Missing valid upstream asset digest')
    if 'sha256:' + hashlib.sha256(data).hexdigest() != digest.lower():
        raise ValueError('ZIP digest mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip() is not None:
            raise ValueError('ZIP CRC check failed')
        if f'{NAME}.dll' not in z.namelist():
            raise ValueError('Missing BMR DLL')
        local = json.loads(z.read(f'{NAME}.json'))
    for key in ('InternalName', 'AssemblyVersion', 'DalamudApiLevel'):
        if local.get(key) != manifest.get(key):
            raise ValueError(f'ZIP manifest mismatch: {key}')


def transform(upstream, previous=None, fetch=get):
    entries = [x for x in upstream if x.get('InternalName') == NAME]
    if len(entries) != 1:
        raise ValueError('Expected exactly one BMR manifest')
    original = entries[0]
    if original.get('DalamudApiLevel') != 13:
        raise ValueError('Upstream BMR no longer API13; review manually')
    current_version = version(original['AssemblyVersion'])
    floor = MINIMUM
    if previous:
        if len(previous) != 1 or previous[0].get('InternalName') != NAME:
            raise ValueError('Unexpected existing mirror contents')
        floor = max(floor, version(previous[0]['AssemblyVersion']))
    if current_version < floor:
        raise ValueError('Refusing version downgrade')
    # Do not advertise unverified testing builds.
    if any(v for k, v in original.items() if k.startswith('DownloadLink') and k not in FIELDS):
        raise ValueError('Additional download channel needs manual review')
    result = copy.deepcopy(original)
    resolved = {}
    for key in FIELDS:
        source = original[key]
        if source in resolved:
            result[key] = resolved[source]
            continue
        if not source.startswith(API_PREFIX) or not source[len(API_PREFIX):].isdigit():
            raise ValueError('Unexpected upstream download URL; review manually')
        asset = json.loads(fetch(source, 'application/vnd.github+json'))
        if str(asset.get('id')) != source[len(API_PREFIX):] or asset.get('state') != 'uploaded':
            raise ValueError('Asset identity or state mismatch')
        direct = asset['browser_download_url']
        expected = DIRECT_PREFIX + NAME + '-v' + original['AssemblyVersion'] + '/' + NAME + '.zip'
        if direct != expected or asset.get('name') != NAME + '.zip':
            raise ValueError('Unexpected release tag or ZIP filename')
        data = fetch(direct, 'application/zip')
        if len(data) != asset.get('size'):
            raise ValueError('ZIP size mismatch')
        verify_zip(data, original, asset.get('digest'))
        result[key] = resolved[source] = direct
    if any(result[k] != v for k, v in original.items() if k not in FIELDS):
        raise AssertionError('Unexpected metadata change')
    return [result]


def main():
    path = Path(__file__).with_name('repo.json')
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
    upstream = json.loads(get(UPSTREAM, 'application/json'))
    result = transform(upstream, previous)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)
    print('Verified BMR version:', result[0]['AssemblyVersion'])

if __name__ == '__main__':
    main()
