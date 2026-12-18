"""All mutations are to in-memory copies, never to signed experiment files."""
from pathlib import Path
import sys,copy,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gate as g
from original_order import extrema
from fractions import Fraction as F


class ExitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved=[g.data(g.HERE/p)for p in ['RESULTS.json','ORIGINAL.json','BOUNDARIES.json']]
        cls.saved.append(g.data(g.HERE/'EVIDENCE.json')['closure'])

    def test_unaltered(self):
        s=g.decision(*self.saved)
        self.assertFalse(s['cleanup_complete']or s['product_ready']or s['edit_authorized'])

    def test_fails_closed(self):
        for n,keys in [
                (0,['item_classification']),(0,['counterexamples']),(0,['authorized']),
                (0,['gate','min_proven_mm']),(0,['gate','conditional']),(0,['gate','kept']),
                (0,['gate','peak_fixed_deg']),(0,['photometric','boundary','front','any_channel_worse']),
                (1,['review','first','cases','certified_full']),(1,['review','public','different']),
                (2,['same_points','wrong_changes_if_applied']),(2,['authorization']),
                (3,['cleanup_complete']),(3,['remaining']),(3,['open_processes']),(3,['removed'])]:
            with self.subTest(keys=keys):
                args=copy.deepcopy(self.saved)
                u=args[n]
                for p in keys[:-1]:
                    u=u[p]
                k=keys[-1]
                if isinstance(u[k],dict):
                    u[k].pop(next(iter(u[k])))
                elif type(u[k])is bool:
                    u[k]=not u[k]
                elif k=='peak_fixed_deg':
                    u[k]=8.00001
                elif k=='min_proven_mm':
                    u[k]=.021
                else:
                    u[k]+=1
                with self.assertRaises(ValueError):
                    g.decision(*args)

    def test_hash(self):
        with self.assertRaises(ValueError):
            g.verify(g.HERE,{'RESULTS.json':[(g.HERE/'RESULTS.json').stat().st_size,'0'*64]})

    def test_extrema(self):
        self.assertEqual(extrema(lambda x,y:(2*x-1)**2+(3*y+1)**2,-1,1,-2,4),(0,178))
        self.assertEqual(extrema(lambda x,y:(x+y-1)**2,-2,2,-3,3),(0,36))
        self.assertEqual(extrema(lambda x,y:x*y,0,3,-2,1),(-6,3))
        self.assertEqual(extrema(lambda x,y:3*x*x+x+y,0,0,-2,2),(-2,2))
        self.assertEqual(extrema(lambda x,y:3*x*x+x+y,-1,1,-1,1),(-F(13,12),5))


if __name__=='__main__':
    unittest.main()
