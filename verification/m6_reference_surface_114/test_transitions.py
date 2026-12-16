"""Additional numerical checks for the research scripts. No private input files."""
from fractions import Fraction
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edge_control import graphs, solve
from edge_pair_proof import bounds
from edge_certificate import proof
from edge_projection import project_steps, slope_rows
from transition import compare


class StudyChecks(unittest.TestCase):
    def test_hinge(self):
        # A flat reference and a unit right triangle lifted at its opposite corner.
        target=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[0.,-1.,0.]])*.001
        current=target.copy()
        current[2,2]=.001
        faces=np.array([[0,1,2],[1,0,3]])
        pair=np.array([[0,1,0,1,1]])
        angle,jump,length,along=compare(current,target,faces,pair)
        self.assertAlmostEqual(abs(angle[0]),45.)
        self.assertAlmostEqual(jump[0],1.)
        self.assertAlmostEqual(length[0],1.)
        self.assertAlmostEqual(along,0.)
        G,initial=slope_rows(current,target,faces,pair,[2])
        self.assertAlmostEqual(G[0,0],-1.)
        self.assertAlmostEqual(initial[0],1.)
        self.assertAlmostEqual((initial+G@np.array([1.]))[0],0.)

    def test_opposite_angles_do_not_cancel(self):
        target=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,1.],[0.,-1.,0.]])*.001
        current=target.copy()
        current[2,2]*=-1
        angle,jump,_,_=compare(current,target,np.array([[0,1,2],[1,0,3]]),
                                np.array([[0,1,0,1,1]]))
        self.assertAlmostEqual(abs(angle[0]),90.)
        self.assertAlmostEqual(jump[0],-2.)

    def test_equal_affine_change_has_no_slope_jump(self):
        empty=next(graphs())[1]
        _,target,tri,pairs,_,_,_,_,_,_=empty
        altered=target.copy()
        altered[:,2]+=.1*target[:,0]-.5*target[:,1]+.0005
        _,jump,_,along=compare(altered,target,tri,pairs)
        self.assertLess(max(abs(jump)),1.e-10)
        self.assertLess(along,1.e-10)

    def test_fixed_total_projection_known_solution(self):
        # J=1-x_0, |J|<=.5, x_0+x_1=.8. Nearest point to (.4,.4) is (.5,.3).
        x,note=project_steps(np.array([[-1.,0.]]),np.array([1.]),1.,
                             np.array([.4,.4]),np.ones(2))
        np.testing.assert_allclose(x,[.5,.3],atol=1.e-9)
        self.assertAlmostEqual(note["primal_cost_mm2"],.01)
        self.assertAlmostEqual(note["dual_bound_mm2"],.01)

    def test_no_solution_for_constant_jump(self):
        x,note=project_steps(np.array([[-1.,-1.]]),np.array([1.]),1.,
                             np.array([.1,.1]),np.ones(2))
        self.assertIsNone(x)
        self.assertEqual(note["status"],"incompatible_constant")

    def test_new_chart_limit_unchanged(self):
        label,params=next(graphs())
        obs=solve(label,params)["states"]
        a,b=obs["uniform"],obs["projected"]
        self.assertIn("angle_farther_from_target",a["reject"])
        self.assertEqual(b["reject"],[])
        self.assertAlmostEqual(a["total_mm"],b["total_mm"],9)
        self.assertLessEqual(b["peak_mm"],a["peak_mm"]+1.e-9)
        self.assertLess(b["max_absolute_reallocation_mm"],.008)

    def test_no_weights_prove_nothing_on_centered_graph(self):
        params=next(graphs())[1]
        result=proof(params,np.zeros((2,len(params[3]))))
        self.assertFalse(result["proven_incompatible"])

    def test_last_opposed_pair_is_exact_for_either_sign(self):
        checked=0
        for label,inputs in graphs():
            if label.startswith("G3_1"):
                result=bounds(inputs)
                exact={r["kind"]:Fraction(r["exact_bound"]) for r in result["terms"]}
                self.assertGreater(exact["min"],exact["max"])
                self.assertEqual(exact["min"]-exact["max"],Fraction(result["exact_gap"]))
                checked+=1
        self.assertEqual(checked,2)


if __name__=="__main__":
    unittest.main()
