"""Mirror all upstream API13 plugin manifests, resolving GitHub asset IDs without changing binaries."""
import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import re
import urllib.request
import zipfile

UPSTREAM = 'https://raw.githubusercontent.com/ffxiv-tc-port/DalamudPluginsTC/main/repo.json'
API_PREFIX = 'https://api.github.com/repos/ffxiv-tc-port/DalamudPluginsTC/releases/assets/'
DIRECT_PREFIX = 'https://github.com/ffxiv-tc-port/DalamudPluginsTC/releases/download/'
FIELDS = ('DownloadLinkInstall', 'DownloadLinkUpdate')
MINIMUM = {'BossModReborn': (7, 30, 0, 105)}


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
    name = manifest['InternalName']
    if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest or ''):
        raise ValueError('Missing valid upstream asset digest')
    if 'sha256:' + hashlib.sha256(data).hexdigest() != digest.lower():
        raise ValueError('ZIP digest mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip() is not None:
            raise ValueError('ZIP CRC check failed')
        # Dalamud runs on Windows: root filenames are case insensitive.
        names = z.namelist()
        def root_file(suffix):
            matches = [p for p in names if p.casefold() == (name + suffix).casefold()]
            if len(matches) != 1:
                raise ValueError(f'Missing or ambiguous {suffix}: ' + repr([p for p in names if p.lower().endswith(suffix) and ("/" not in p or name.lower() in p.lower())][:20]))
            return matches[0]
        root_file('.dll')
        local = json.loads(z.read(root_file('.json')))
    for key in ('InternalName', 'AssemblyVersion', 'DalamudApiLevel'):
        actual, expected = local.get(key), manifest.get(key)
        if actual == expected:
            continue
        # Windows filenames are case-insensitive; installer writes catalog manifest.
        if (key == 'InternalName' and name == 'GatherbuddyReborn'
                and actual == 'GatherBuddyReborn' and expected == name):
            continue
        # Verified maintenance-only upstream release. Scope exception to exact asset.
        if (key == 'AssemblyVersion' and name == 'Crossingway'
                and actual == '7.30.0' and expected == '7.30.0.2'
                and digest.lower() == 'sha256:6da22ac1ff74d210cd189b8305ac3bd621c71070b8076b511928474448dc4bd9'):
            continue
        raise ValueError(f'ZIP manifest mismatch: {key}: ZIP={actual!r}, catalog={expected!r}')


def index(entries):
    result = {}
    if not isinstance(entries, list):
        raise ValueError('Manifest must be a list')
    for entry in entries:
        name = entry['InternalName']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', name) or name in result:
            raise ValueError('Invalid or duplicate InternalName')
        result[name] = entry
    return result


def convert(original, previous, cache, fetch=get):
    name = original['InternalName']
    v = original['AssemblyVersion']
    floor = MINIMUM.get(name, (0, 0, 0, 0))
    if previous:
        floor = max(floor, version(previous['AssemblyVersion']))
    if version(v) < floor:
        raise ValueError('Refusing version downgrade')
    if any(value for key, value in original.items() if key.startswith('DownloadLink') and key not in FIELDS):
        raise ValueError('Additional download channel needs manual review')
    result = copy.deepcopy(original)
    verified = {}
    for key in FIELDS:
        source = original[key]
        if not source.startswith(API_PREFIX) or not source[len(API_PREFIX):].isdigit():
            raise ValueError('Unexpected upstream download URL; review manually')
        expected = DIRECT_PREFIX + name + '-v' + v + '/' + name + '.zip'
        if source in verified:
            result[key] = verified[source]['url']
            continue
        asset = json.loads(fetch(source, 'application/vnd.github+json'))
        if str(asset.get('id')) != source[len(API_PREFIX):] or asset.get('state') != 'uploaded':
            raise ValueError('Asset identity or state mismatch')
        if asset.get('browser_download_url') != expected or asset.get('name') != name + '.zip':
            raise ValueError('Unexpected release tag or ZIP filename')
        digest = asset.get('digest')
        if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest or ''):
            raise ValueError('Missing valid upstream asset digest')
        record = {'url': expected, 'digest': digest, 'size': asset['size'],
                  'name': name, 'version': v, 'api': original['DalamudApiLevel']}
        if cache.get(source) != record:
            data = fetch(expected, 'application/zip')
            if len(data) != asset['size']:
                raise ValueError('ZIP size mismatch')
            verify_zip(data, original, digest)
        result[key] = expected
        verified[source] = record
    if any(result[k] != value for k, value in original.items() if k not in FIELDS):
        raise AssertionError('Unexpected metadata change')
    return result, verified


def transform(upstream, previous=None, cache=None, fetch=get, workers=6):
    originals = index(upstream)
    prior = index(previous or [])
    cache = cache or {}
    if not originals:
        raise ValueError('Refusing empty upstream manifest')
    def work(item):
        name, original = item
        if original.get('DalamudApiLevel') != 13:
            return name, None, {}, 'Excluded: not API13'
        try:
            result, verified = convert(original, prior.get(name), cache, fetch)
            return name, result, verified, None
        except Exception as exc:
            # Only retain previously published entries; never publish an unverified new one.
            old = prior.get(name)
            if old and old.get('DalamudApiLevel') == 13:
                return name, old, {k: v for k, v in cache.items() if v.get('name') == name}, str(exc)
            return name, None, {}, str(exc)
    result, records, errors, excluded = [], {}, {}, {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for name, entry, verified, error in pool.map(work, originals.items()):
            if entry is not None:
                result.append(entry)
                records.update(verified)
            if error:
                (excluded if error.startswith('Excluded:') else errors)[name] = error
                print(f'{name}: {error}', flush=True)
            else:
                print(f"{name}: verified {entry['AssemblyVersion']}", flush=True)
    return result, records, errors, excluded


def write_json(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def main():
    root = Path(__file__).parent
    path, state = root / 'repo.json', root / 'verified_assets.json'
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    cache = json.loads(state.read_text(encoding='utf-8')) if state.exists() else {}
    upstream = json.loads(get(UPSTREAM, 'application/json'))
    result, records, errors, excluded = transform(upstream, previous, cache)
    write_json(path, result)
    write_json(state, records)
    write_json(root / 'sync_report.json', {'upstream': len(upstream), 'published': len(result),
               'verified_current': len(result) - sum(name in index(result) for name in errors),
               'errors': errors, 'excluded': excluded})
    print(f'Published {len(result)}/{len(upstream)}; errors: {len(errors)}; excluded: {len(excluded)}')
    return bool(errors)

if __name__ == '__main__':
    raise SystemExit(main())
