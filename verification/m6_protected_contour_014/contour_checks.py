"""Synthetic-only contour fixtures and static isolation checks; no asset run."""

import ast
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import unittest

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_shape_pretrain_001/private/deps"))
sys.path.insert(0, str(HERE))

import numpy as np
from scipy.sparse.csgraph import dijkstra
import contour


def mapping_for(anchors):
    return {
        "stations": [
            {"source_ids": [anchor, 0, 0], "barycentric_weights": [1.0, 0.0, 0.0]}
            for anchor in anchors
        ]
    }


def diamond():
    vertices = np.array(
        [
            [0, 0, 0], [1, 1, 0], [1, -1, 0], [2, 0, 0],
            [0, 0, 3], [2, 0, 3], [1, 2, 0], [1, 3, 0],
        ], dtype=np.float64,
    )
    faces = np.array([[0, 1, 4], [0, 2, 4], [1, 3, 5], [2, 3, 5], [1, 6, 7]])
    return vertices, faces


class ContourChecks(unittest.TestCase):
    def setUp(self):
        self.vertices, self.faces = diamond()
        self.mapping = mapping_for([0, 3, 0, 3, 0])

    def run_contour(self, editable=None, **overrides):
        arguments = dict(
            vertices_world=self.vertices, faces=self.faces,
            editable_ids=list(range(8)) if editable is None else editable,
            mapping=self.mapping,
        )
        arguments.update(overrides)
        return contour.build_contour(**arguments)

    def test_ordered_stations_and_lower_source_tie(self):
        actual = self.run_contour()
        self.assertEqual(actual["anchors"], [0, 3, 0, 3, 0])
        self.assertEqual(actual["station_paths"], [[0, 1, 3], [3, 1, 0]] * 2)
        self.assertEqual(actual["full_line"], [0, 1, 3])
        self.assertEqual(actual["line"], [0, 1, 3])
        self.assertEqual(actual["ring"], [2, 4, 5, 6, 7])
        np.testing.assert_allclose(actual["station_path_lengths"], [2 * math.sqrt(2)] * 4)
        self.assertAlmostEqual(actual["total_path_length"], 8 * math.sqrt(2))

    def test_anchor_weight_tie_ignores_lower_id_at_smaller_weight(self):
        mapping = {"stations": [dict(source_ids=[3, 2, 1], barycentric_weights=[0.5, 0.5, 0])] * 5}
        actual = self.run_contour(mapping=mapping)
        self.assertEqual(actual["anchors"], [2] * 5)
        self.assertEqual(actual["station_paths"], [[2]] * 4)
        self.assertEqual(actual["station_path_lengths"], [0.0] * 4)

    def test_ring_starts_after_intersection(self):
        actual = self.run_contour(editable=[0, 3, 2, 4, 5, 6, 7])
        self.assertEqual(actual["full_line"], [0, 1, 3])
        self.assertEqual(actual["line"], [0, 3])
        self.assertEqual(actual["ring"], [2, 4, 5])
        self.assertTrue(set(actual["ring"]).isdisjoint(actual["line"]))
        self.assertTrue(set(actual["ring"]) <= {0, 3, 2, 4, 5, 6, 7})

    def test_no_second_ring_or_domain_escape(self):
        actual = self.run_contour(editable=[0, 2, 5, 6, 7])
        self.assertEqual(actual["line"], [0])
        self.assertEqual(actual["ring"], [2])

    def test_empty_editable_retains_full_paths(self):
        actual = self.run_contour(editable=[])
        self.assertEqual(actual["line"], [])
        self.assertEqual(actual["ring"], [])
        self.assertEqual(actual["full_line"], [0, 1, 3])

    def test_world_edge_lengths_determine_path(self):
        moved = self.vertices.copy()
        moved[1] = [1, 2, 0]
        actual = self.run_contour(vertices_world=moved)
        self.assertEqual(actual["station_paths"][0], [0, 2, 3])
        self.assertAlmostEqual(actual["station_path_lengths"][0], 2 * math.sqrt(2))

    def test_face_order_orientation_duplicates_and_editable_order(self):
        reference = self.run_contour()
        permuted = np.concatenate((self.faces[::-1, ::-1], self.faces, self.faces))
        self.assertEqual(self.run_contour(faces=permuted, editable=[7, 0, 6, 5, 4, 3, 2, 1, 0]), reference)

    def test_zero_length_edges_remain_traversable_and_acyclic(self):
        actual = self.run_contour(vertices_world=np.zeros_like(self.vertices))
        self.assertEqual(actual["station_paths"], [[0, 1, 3], [3, 1, 0]] * 2)
        self.assertEqual(actual["station_path_lengths"], [0.0] * 4)
        for path in actual["station_paths"]:
            self.assertEqual(len(path), len(set(path)))

    def test_path_lengths_match_scipy_on_synthetic_mesh(self):
        graph = contour._mesh_graph(self.vertices, self.faces)
        self.assertTrue(graph.has_sorted_indices)
        actual = self.run_contour()
        for source, target, length in zip(actual["anchors"][:-1], actual["anchors"][1:], actual["station_path_lengths"]):
            self.assertEqual(length, float(dijkstra(graph, directed=False, indices=source)[target]))

    def test_mapping_unrelated_fields_are_ignored(self):
        expected = self.run_contour()
        self.mapping["F_source_ids"] = object()
        self.mapping["editable_I"] = object()
        for station in self.mapping["stations"]:
            station["world"] = object()
            station["image_pixel"] = object()
            station["triangle_row"] = object()
        self.assertEqual(self.run_contour(), expected)

    def test_inputs_are_unchanged(self):
        vertices, faces = self.vertices.copy(), self.faces.copy()
        encoded_mapping = json.dumps(self.mapping, sort_keys=True)
        self.vertices.flags.writeable = False
        self.faces.flags.writeable = False
        self.run_contour()
        np.testing.assert_array_equal(self.vertices, vertices)
        np.testing.assert_array_equal(self.faces, faces)
        self.assertEqual(json.dumps(self.mapping, sort_keys=True), encoded_mapping)

    def test_disconnected_anchor_raises(self):
        vertices = np.concatenate((self.vertices, [[99, 99, 99]]))
        with self.assertRaisesRegex(ValueError, "no triangle-edge path"):
            self.run_contour(vertices_world=vertices, mapping=mapping_for([0, 8, 0, 3, 0]))

    def test_invalid_inputs_are_rejected(self):
        bad = [
            dict(editable_ids=[0, True]), dict(editable_ids=[0, 1.5]),
            dict(editable_ids=[-1]), dict(editable_ids=[8]),
            dict(mapping=mapping_for([0] * 4)),
            dict(mapping=mapping_for([8] * 5)),
            dict(mapping={"stations": [dict(source_ids=[0, 1, 2], barycentric_weights=[1, float("nan"), 0])] * 5}),
            dict(mapping={"stations": [dict(source_ids=[0, 1, 2], barycentric_weights=[1, -1, 0])] * 5}),
            dict(faces=np.array([[0, 1, 8]])), dict(faces=np.array([[0.0, 1.0, 2.0]])),
            dict(faces=np.array([[0, 1, 2, 3]])),
            dict(vertices_world=np.full((8, 3), np.inf)),
        ]
        for override in bad:
            with self.subTest(keys=list(override)):
                with self.assertRaises(ValueError):
                    self.run_contour(**override)

    def test_static_no_file_or_execution_dependency(self):
        source = (HERE / "contour.py").read_text(encoding="utf8")
        tree = ast.parse(source)
        roots = {
            node.module.split(".")[0] for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        } | {
            alias.name.split(".")[0] for node in ast.walk(tree)
            if isinstance(node, ast.Import) for alias in node.names
        }
        self.assertEqual(roots, {"collections", "heapq", "math", "numbers", "numpy", "scipy"})
        forbidden_calls = {"open", "exec", "eval", "__import__", "compile"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, forbidden_calls)


def main():
    started_wall, started_cpu = time.perf_counter(), time.process_time()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ContourChecks)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    source_bytes = (HERE / "contour.py").read_bytes()
    evidence = {
        "scope": "synthetic meshes and contour module AST only; no 005 variant numerical run",
        "passed": result.wasSuccessful(), "tests_run": result.testsRun,
        "failures": len(result.failures), "errors": len(result.errors),
        "contour_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "numpy_version": np.__version__,
        "measured_wall_s": time.perf_counter() - started_wall,
        "measured_cpu_s": time.process_time() - started_cpu,
    }
    print(json.dumps(evidence, ensure_ascii=False))
    if len(sys.argv) > 1:
        (HERE / sys.argv[1]).write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
