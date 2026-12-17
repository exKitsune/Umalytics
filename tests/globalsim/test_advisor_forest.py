"""Numerical behaviour of the stdlib-only packed tree evaluator."""
import base64
import importlib.util
import math
from pathlib import Path
import random
import struct
import sys
import unittest
import zlib


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'desktop'))
from advisor_forest import unpack
from advisor_personalize import predict


def load_tool():
    spec = importlib.util.spec_from_file_location('codec',ROOT/'scripts/solo-forest.py')
    codec = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(codec)
    return codec


class ForestTests(unittest.TestCase):
    def test_packed_matches_reference_on_split_thresholds(self):
        rng = random.Random(527767)
        names = ['a','b','c','d']
        cuts = [-1e-35,-1e-45,0.,.5000000000000001,.7,3.,1029.25]
        def tree(depth):
            if depth==0 or rng.random()<.18:
                return rng.uniform(-.12,.27)
            return [rng.randrange(4),rng.choice(cuts),tree(depth-1),tree(depth-1)]
        data = [tree(6) for _ in range(63)]+[.5,[1,-1e-35,1.,0.]]
        expected = dict(features=names,trees=data)
        packed = load_tool().pack(names,data)
        for x in cuts:
            for t in (x,math.nextafter(x,-math.inf),math.nextafter(x,math.inf)):
                row = dict.fromkeys(names,t)
                self.assertEqual(predict(packed,row),predict(expected,row))
        for _ in range(128):
            row = {k:rng.choice(cuts+[rng.random()]) for k in names}
            self.assertEqual(predict(packed,row),predict(expected,row))
        a = unpack(packed['packed'],4,len(data))
        self.assertIs(a,unpack(packed['packed'],4,len(data)))

    def test_invalid_offsets_and_leaf_payloads_fail(self):
        for codes,values in [([1,2],[0.]),([0,1],[1.]),([65535,7],[.5]),
                ([0,3,65535,0,65535,0],[0.,1.,2.]),([65535,0],[math.inf]),
                ([65535,0,65535,0],[1.,2.]),([65535,0],[])]:
            raw = struct.pack('<'+'H'*len(codes)+'d'*len(values),*codes,*values)
            blob = base64.b64encode(zlib.compress(raw))
            with self.subTest(codes=codes), self.assertRaises(ValueError):
                unpack(blob,1,1)


if __name__=='__main__':
    unittest.main()
