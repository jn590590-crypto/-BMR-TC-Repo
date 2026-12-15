import copy
import hashlib
import io
import json
import unittest
import zipfile
import urllib.error
from unittest.mock import patch, MagicMock
from sync import API_PREFIX, DIRECT_PREFIX, TAG_PREFIX, transform, verify_zip, get


def fixture(name='BossModReborn', v='7.30.0.105', id=1, api=13):
    src = API_PREFIX + str(id)
    direct = DIRECT_PREFIX + name + '-v' + v + '/' + name + '.zip'
    entry = dict(InternalName=name, AssemblyVersion=v, DalamudApiLevel=api,
                 DownloadLinkInstall=src, DownloadLinkUpdate=src, Author='upstream')
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr(name + '.dll', b'test only')
        z.writestr(name + '.json', json.dumps(entry))
    data = b.getvalue()
    asset = dict(id=id, state='uploaded', browser_download_url=direct, name=name + '.zip',
                 size=len(data), digest='sha256:' + hashlib.sha256(data).hexdigest())
    release = dict(tag_name=name + '-v' + v, draft=False, assets=[asset])
    return entry, {src: json.dumps(asset).encode(), direct: data,
                   TAG_PREFIX + release['tag_name']: json.dumps(release).encode()}


class Mirror(unittest.TestCase):
    def setUp(self):
        self.a, self.files = fixture()
        self.b, f = fixture('AutoDuty', '7.30.0.20', 2)
        self.files.update(f)
        self.fetch = lambda url, accept: self.files[url]

    def run_sync(self, entries, prior=None, cache=None, fetch=None):
        return transform(entries, prior, cache, fetch or self.fetch, workers=1)

    def test_all_and_metadata(self):
        result, records, errors, _ = self.run_sync([self.a,self.b])
        self.assertEqual(len(result),2)
        self.assertEqual(len(records),2)
        self.assertFalse(errors)
        for original, current in zip([self.a,self.b],result):
            self.assertEqual({k for k in original if original[k]!=current[k]},
                             {'DownloadLinkInstall','DownloadLinkUpdate'})

    def direct(self, entry):
        direct = DIRECT_PREFIX + entry['InternalName'] + '-v' + entry['AssemblyVersion'] + '/' + entry['InternalName'] + '.zip'
        return dict(entry, DownloadLinkInstall=direct, DownloadLinkUpdate=direct)

    def test_direct_release_and_existing_cache(self):
        old, cache, _, _ = self.run_sync([self.a, self.b])
        def metadata_only(url, accept):
            self.assertTrue(url.startswith(TAG_PREFIX))
            return self.fetch(url, accept)
        result, records, errors, _ = self.run_sync(
            [self.direct(self.a), self.direct(self.b)], old, cache, metadata_only)
        self.assertEqual(result, old)
        self.assertEqual(records, cache)
        self.assertFalse(errors)

    def test_new_direct_release(self):
        entry = self.direct(self.a)
        result, records, errors, _ = self.run_sync([entry])
        self.assertEqual(result, [entry])
        self.assertIn(API_PREFIX + '1', records)
        self.assertFalse(errors)

    def test_mixed_formats_verify_once(self):
        entry = dict(self.a, DownloadLinkUpdate=self.direct(self.a)['DownloadLinkUpdate'])
        urls = []
        def fetch(url, accept):
            urls.append(url)
            return self.fetch(url, accept)
        result, records, errors, _ = self.run_sync([entry], fetch=fetch)
        self.assertEqual(result, [self.direct(self.a)])
        self.assertEqual(len(records), 1)
        self.assertFalse(errors)
        self.assertEqual(urls.count(entry['DownloadLinkUpdate']), 1)

    def test_direct_rejects_unknown_origin_and_tag(self):
        entry = self.direct(self.a)
        for url in ('https://example.com/BossModReborn.zip',
                    entry['DownloadLinkInstall'].replace('7.30.0.105', '7.30.0.104'),
                    entry['DownloadLinkInstall'] + '?x=1'):
            result, _, errors, _ = self.run_sync([dict(entry, DownloadLinkInstall=url), self.b])
            self.assertEqual(len(result), 1)
            self.assertIn('BossModReborn', errors)

    def test_direct_rejects_bad_metadata(self):
        entry = self.direct(self.a)
        key = TAG_PREFIX + 'BossModReborn-v7.30.0.105'
        original = json.loads(self.files[key])
        for change in ('draft', 'wrong_tag', 'wrong_url', 'missing_zip', 'duplicate_zip', 'bad_hash', 'bad_size'):
            release = copy.deepcopy(original)
            asset = release['assets'][0]
            if change == 'draft': release['draft'] = True
            elif change == 'wrong_tag': release['tag_name'] = 'wrong'
            elif change == 'wrong_url': asset['browser_download_url'] = 'https://example.com/wrong.zip'
            elif change == 'missing_zip': release['assets'] = []
            elif change == 'duplicate_zip': release['assets'].append(asset)
            elif change == 'bad_hash': asset['digest'] = 'sha256:' + '0' * 64
            elif change == 'bad_size': asset['size'] += 1
            self.files[key] = json.dumps(release).encode()
            result, _, errors, _ = self.run_sync([entry, self.b])
            self.assertEqual(len(result), 1, change)
            self.assertIn('BossModReborn', errors, change)

    def test_direct_downgrade_and_api_exclusion(self):
        old, cache, _, _ = self.run_sync([self.a, self.b])
        entry, f = fixture('BossModReborn', '7.30.0.104', 3)
        self.files.update(f)
        result, _, errors, excluded = self.run_sync(
            [self.direct(entry), dict(self.direct(self.b), DalamudApiLevel=14)], old, cache)
        self.assertEqual(result, [old[0]])
        self.assertIn('BossModReborn', errors)
        self.assertIn('AutoDuty', excluded)

    def test_transient_http_retries_and_permanent_404(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'ok'
        with patch('sync.time.sleep') as sleep, patch('sync.urllib.request.urlopen') as open_url:
            open_url.side_effect = [urllib.error.HTTPError('https://example.com', 503, 'retry', {}, None), response]
            self.assertEqual(get('https://example.com', 'application/json'), b'ok')
            self.assertEqual(open_url.call_count, 2)
            sleep.assert_called_once_with(1)
        with patch('sync.time.sleep') as sleep, patch('sync.urllib.request.urlopen') as open_url:
            open_url.side_effect = urllib.error.HTTPError('https://example.com', 404, 'missing', {}, None)
            with self.assertRaises(urllib.error.HTTPError):
                get('https://example.com', 'application/json')
            self.assertEqual(open_url.call_count, 1)
            sleep.assert_not_called()

    def test_new_plugin(self):
        old, cache, _, _ = self.run_sync([self.a])
        result, _, errors, _ = self.run_sync([self.a,self.b],old,cache)
        self.assertEqual(len(result),2)
        self.assertFalse(errors)

    def test_cache(self):
        old, cache, _, _ = self.run_sync([self.a,self.b])
        def metadata_only(url, accept):
            self.assertTrue(url.startswith(API_PREFIX))
            return self.fetch(url,accept)
        result, _, errors, _ = self.run_sync([self.a,self.b],old,cache,metadata_only)
        self.assertEqual(result,old)
        self.assertFalse(errors)

    def test_bad_hash_new_plugin(self):
        self.files[self.b['DownloadLinkInstall']] = self.files[self.b['DownloadLinkInstall']].replace(b'sha256:', b'sha256:0')
        result, _, errors, _ = self.run_sync([self.a,self.b])
        self.assertEqual(len(result),1)
        self.assertIn('AutoDuty',errors)

    def test_failure_isolation_and_keep_prior(self):
        old, cache, _, _ = self.run_sync([self.a,self.b])
        b2, f = fixture('AutoDuty','7.30.0.21',3)
        self.files.update(f)
        self.files.pop(b2['DownloadLinkInstall'])
        result, _, errors, _ = self.run_sync([self.a,b2],old,cache)
        self.assertEqual(result,old)
        self.assertIn('AutoDuty',errors)

    def test_downgrade(self):
        old, cache, _, _ = self.run_sync([self.a,self.b])
        b2, f = fixture('AutoDuty','7.30.0.19',3)
        self.files.update(f)
        result, _, errors, _ = self.run_sync([self.a,b2],old,cache)
        self.assertEqual(result,old)
        self.assertIn('AutoDuty',errors)

    def test_api_change(self):
        old, cache, _, _ = self.run_sync([self.a,self.b])
        b2 = dict(self.b, DalamudApiLevel=14)
        result, _, errors, excluded = self.run_sync([self.a,b2],old,cache)
        self.assertEqual(len(result),1)
        self.assertIn('AutoDuty',excluded)
        self.assertFalse(errors)

    def test_removed_plugin(self):
        old, cache, _, _ = self.run_sync([self.a,self.b])
        result, records, _, _ = self.run_sync([self.a],old,cache)
        self.assertEqual(len(result),1)
        self.assertEqual(len(records),1)

    def test_duplicate_and_empty(self):
        for entries in ([self.a,self.a],[]):
            with self.assertRaises(ValueError):
                self.run_sync(entries)

    def test_invalid_zip_manifest(self):
        data = next(v for k,v in self.files.items() if k.startswith(DIRECT_PREFIX))
        with self.assertRaises(ValueError):
            verify_zip(data,dict(self.a,AssemblyVersion='7.30.0.106'),
                       'sha256:' + hashlib.sha256(data).hexdigest())

    def test_unsupported_channel(self):
        result, _, errors, _ = self.run_sync([dict(self.a,DownloadLinkTesting='https://example.com/test.zip'),self.b])
        self.assertEqual(len(result),1)
        self.assertIn('BossModReborn',errors)

    def test_gatherbuddy_windows_casing(self):
        entry, files = fixture('GatherbuddyReborn','7.30.0.26',4)
        local = dict(entry, InternalName='GatherBuddyReborn')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('GatherBuddyReborn.dll',b'test')
            z.writestr('GatherBuddyReborn.json',json.dumps(local))
        data = buf.getvalue()
        digest = 'sha256:' + hashlib.sha256(data).hexdigest()
        verify_zip(data,entry,digest)
        with self.assertRaises(ValueError):
            verify_zip(data,dict(entry,DalamudApiLevel=14),digest)

    def test_crossingway_different_digest_rejected(self):
        entry, files = fixture('Crossingway','7.30.0.2',4)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('Crossingway.dll',b'test')
            z.writestr('Crossingway.json',json.dumps(dict(entry, AssemblyVersion='7.30.0')))
        data = buf.getvalue()
        with self.assertRaises(ValueError):
            verify_zip(data,entry,'sha256:' + hashlib.sha256(data).hexdigest())

if __name__ == '__main__':
    unittest.main()
