"""Offline negative controls. A rejected document must never reach a publication step."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from radar_product import ROOT, public_files, renderer, run
from radar_current import verify


class Public(unittest.TestCase):
    def setUp(self):
        self.source=ROOT/'assets/data'
        self.script=ROOT/'assets/radar-current.js'
        self.doc=json.loads((self.source/'radar-current-cn.json').read_bytes())
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder=Path(d.name)

    def rejects(self,doc):
        with self.assertRaises(ValueError):
            verify(doc,'CN',datetime.now(timezone.utc))
        with self.assertRaises(ValueError):
            renderer(doc,'CN',self.script)

    def test_manual_verified_cannot_mask_test_input(self):
        for target,values in [
            ('core',dict(id='test-fixture-1',name='合成分组 25',link='https://example.com/market')),
            ('core',dict(id='cn-test-fixture-1')),('core',dict(id='cn-asset123')),
            ('core',dict(name='合成分组 ２５')),('core',dict(record='https://github.com/other/fixture')),
            ('core',dict(first='2026-12-31T15:01:00+08:00')),
            ('core',dict(link='https://stockanalysis.com.example.com/x')),
            ('member',dict(name='fixture-99')),('member',dict(link='https://example.com/a')),
            ('row',dict(source='https://example.com/x')),('row',dict(method='synthetic/1')),
            ('row',dict(context='模拟时钟')),('row',dict(clock='simulation')),
            ('doc',dict(scope='diagnostic-synthetic-members-and-clocks')),
            ('row',dict(watch=[dict(name='合成分组 9',id='cn-stage',why='sample',
                                    link='https://www.cls.cn/detail/2578201')]))]:
            with self.subTest(target=target,fields=tuple(values)):
                doc=deepcopy(self.doc)
                row=doc['records'][-1]
                core=row['core'][0]
                dict(doc=doc,row=row,core=core,member=core['representatives'][0])[target].update(values)
                self.rejects(doc)

    def test_archive_cannot_render_by_itself(self):
        self.doc['records'].pop()
        self.rejects(self.doc)

    def test_unlinked_file_and_renamed_internal_html(self):
        for name in ['preview.html','scripts/test_market_radar.py','assets/synthetic.json',
                     'internal-regression.html','unlinked/shadow.sqlite']:
            p=self.folder/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text('empty')
            with self.assertRaises(ValueError):
                public_files(self.folder)
            p.unlink()
        (self.folder/'scripts').rmdir()
        public_files(self.folder)
        (self.folder/'notes.html').write_text('<body>合成分组 25</body>')
        with self.assertRaises(ValueError):
            public_files(self.folder)

    def test_site_matches_renderer_and_all_three_inputs(self):
        d=self.folder/'assets/data'
        d.mkdir(parents=True)
        shutil.copyfile(ROOT/'market-radar.html',self.folder/'market-radar.html')
        for js in ['radar-current.js','radar-history.js','radar.js','radar-audit.js']:
            shutil.copyfile(ROOT/'assets'/js,d.parent/js)
        for p in self.source.glob('radar-current-*.json'):
            shutil.copyfile(p,d/p.name)
        run(self.source,self.folder)
        (d/'radar-current-us.json').write_text('{}')
        with self.assertRaises(ValueError):
            run(self.source,self.folder)

    def test_nonzero_cli_even_if_method_says_verified(self):
        for p in self.source.glob('radar-current-*.json'):
            shutil.copyfile(p,self.folder/p.name)
        path=self.folder/'radar-current-us.json'
        d=json.loads(path.read_text())
        row=d['records'][-1]
        story=(row['core'] or row['watch'])[0]
        story.update(id='test-fixture-1',name='合成分组 25',link='https://example.com/data')
        path.write_text(json.dumps(d))
        cmd=[sys.executable,'-B',str(ROOT/'scripts/radar_product.py'),'--data',str(self.folder)]
        result=subprocess.run(cmd,capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertIn(b'Preserve',result.stderr)
