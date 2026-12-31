from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import unittest
import numpy as np
from engine import radar,snapshot
class Output(unittest.TestCase):
    def test_headers(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'test.csv'
            path.write_text('date,x,x\n2024-04-01,0.0,0.0\n')
            with self.assertRaises(ValueError):radar.read(path)
    def test_snapshot_lease(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'syn.json'
            r=pd.DataFrame(np.random.default_rng(4).normal(0,.02,(90,15)),index=pd.bdate_range('2026-01-05',periods=90),columns=list('ABCDEFGHIJKLMNO'))
            expected=r.index[-1].date().isoformat()
            with patch.object(snapshot,'inputs',return_value=(r,{},{})):
                snapshot.export(Path(d),path,'tdx',expected)
                prior=path.read_bytes()
                snapshot.export(Path(d),path,'tdx',expected)
                for day in ('2026-01-01','2027-01-01'):
                    with self.assertRaises(ValueError):snapshot.export(Path(d),path,'tdx',day)
                r.iloc[-1,0]=.5
                with self.assertRaises(ValueError):snapshot.export(Path(d),path,'tdx',expected)
                self.assertEqual(path.read_bytes(),prior)
