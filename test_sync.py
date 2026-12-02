import copy
import hashlib
import io
import json
import unittest
import zipfile
from sync import API_PREFIX, DIRECT_PREFIX, transform, verify_zip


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
    return entry, {src: json.dumps(asset).encode(), direct: data}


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
