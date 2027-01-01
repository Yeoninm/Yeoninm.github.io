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
from radar_current import lifespan, session_close, verify
from radar_core import CLOSED, sessions
from radar_observations import EARLY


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

    def test_cross_runtime_calendar_and_lag(self):
        program="""const {calendar,closeTime,validSpan,validInterval}=require(process.argv[1]);
        const z=JSON.parse(require('fs').readFileSync(0,'utf8'));
        console.log(JSON.stringify({
            dates:['CN','US'].map(k=>[...calendar(k)].map(([d,i])=>[closeTime(k,d),i])),
            spans:z.spans.map(([k,s,r])=>validSpan(k,s,r)),
            clocks:z.clocks.map(([k,r])=>validInterval(k,r))
        }))"""
        spans=[]
        for market,burst,first,end in [
                ('US','2026-12-31','2026-12-31','2026-12-31'),
                ('US','2026-03-06','2026-03-05','2026-03-09'),
                ('CN','2026-09-30','2026-10-08','2026-10-09'),
                ('CRYPTO','2026-12-30','2026-12-31','2027-01-01')]:
            days,lag=lifespan(market,burst,first,end)
            for d,l in [(days,lag),(999,-900),(days+1,lag),(days,lag-1)]:
                spans.append([market,dict(first=first,burst=burst,days=d,lag=l),dict(asOf=end)])
        clocks=[['US',dict(asOf='2026-12-24T12:00:00-05:00',validUntil='2026-12-24T14:00:00-05:00')],
                ['US',dict(asOf='2026-12-24T13:00:01-05:00',validUntil='2026-12-28T16:00:00-05:00')],
                ['US',dict(asOf='2026-03-06T16:00:00-05:00',validUntil='2026-03-09T17:00:01-04:00')],
                ['CN',dict(asOf='2026-12-31T15:00:00+08:00',validUntil='2027-01-04T15:00:00+08:00')],
                ['CRYPTO',dict(asOf='2026-12-31T23:00:00+00:00',validUntil='2027-01-01T00:00:01+00:00')]]
        out=json.loads(subprocess.check_output(['node','-e',program,str(self.script)],
                       input=json.dumps(dict(spans=spans,clocks=clocks)).encode(),timeout=15))
        for key,dates in zip(('CN','US'),out['dates']):
            days=sessions(key,str(max(CLOSED[key]))+'-12-31')
            expected=[[d+('T15:00:00' if key=='CN' else 'T13:00:00' if d in EARLY else 'T16:00:00'),i]
                      for i,d in enumerate(days)]
            self.assertEqual(dates,expected)
        self.assertEqual(session_close('US','2026-12-24').isoformat(),'2026-12-24T13:00:00-05:00')
        self.assertEqual(out['spans'],[True,False,False,False]*4)
        self.assertEqual(out['clocks'],[True,False,False,True,False])

    def test_impossible_lifespan_and_expiry(self):
        for update in [dict(days=999,lag=-900),dict(days=12),dict(lag=-1),dict(burst='2026-12-20')]:
            doc=deepcopy(self.doc)
            doc['records'][-1]['core'][0].update(update)
            self.rejects(doc)
        self.doc['records'][-1]['validUntil']='2027-01-04T15:00:01+08:00'
        self.rejects(self.doc)

    def test_review_must_be_forward_at_assessment_and_live_when_issued(self):
        sample=self.doc['records'][-1]['core'][0]['review']
        verify(self.doc,'CN',datetime.now(timezone.utc))
        renderer(self.doc,'CN',self.script)
        for dates in [['2026-12-01','2026-12-02','2026-12-03','2026-12-04','2026-12-07'],
                      ['2026-12-31',*sample['window'][:4]],
                      ['2027-01-01',*sample['window'][:4]],
                      list(reversed(sample['window']))]:
            doc=deepcopy(self.doc)
            doc['records'][-1]['core'][0]['review']['window']=dates
            self.rejects(doc)
        sample['at']='2026-12-21T09:30:00+08:00'
        sample['window']=['2026-12-22','2026-12-23','2026-12-24','2026-12-25','2026-12-28']
        self.rejects(self.doc)

    def test_review_calendar_boundary_and_historical_cache(self):
        program="""const {expiredReview,validReviewDates}=require(process.argv[1]);
        const samples=JSON.parse(require('fs').readFileSync(0,'utf8'));
        console.log(JSON.stringify(samples.map(([k,v,boundary])=>{
          const last=new Date(boundary);
          return [validReviewDates(k,v,{issuedAt:v.at}),
                  expiredReview(k,v,new Date(+last-1000)),expiredReview(k,v,last)];
        })))"""
        cases=[['US',dict(at='2027-01-01T09:45:01-05:00',window=['2027-01-04','2027-01-05','2027-01-06','2027-01-07','2027-01-08']),'2027-01-08T16:00:00-05:00'],
               ['US',dict(at='2026-12-17T15:05:00-05:00',window=['2026-12-18','2026-12-21','2026-12-22','2026-12-23','2026-12-24']),'2026-12-24T13:00:00-05:00'],
               ['CRYPTO',dict(at='2027-01-01T14:45:01+00:00',window=['2027-01-02','2027-01-03','2027-01-04','2027-01-05','2027-01-06']),'2027-01-07T00:00:00+00:00']]
        out=json.loads(subprocess.check_output(['node','-e',program,str(self.script)],
                       input=json.dumps(cases).encode(),timeout=15))
        self.assertEqual(out,[[True,False,True]]*3)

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
        with self.assertRaises(ValueError):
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
        with self.assertRaises(ValueError):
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


    def test_borrowed_source_and_different_issuer_cannot_self_verify(self):
        from radar_current import validate_fields
        doc=deepcopy(self.doc)
        core=doc['records'][-1]['core'][0]
        core.update(id='cn-green-hydrogen',name='绿色制氢',why='电解槽订单上调')
        core['representatives'][0]['name']='制氢材料'
        # The links and all timestamps are real. Schema checks alone should still pass.
        validate_fields(doc,'CN',datetime.now(timezone.utc))
        self.rejects(doc)
        doc=deepcopy(self.doc)
        doc['records'][-1]['core'][0]['representatives'].reverse()
        self.rejects(doc)
