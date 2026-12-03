"""Keep the current selector limited to a configured read-only point request."""

from unittest import TestCase

from human_eye_plugin.local_refine import LocalRefinement


class CurrentSelectorTest(TestCase):
    def setUp(self):
        self.editor = object.__new__(LocalRefinement)
        self.editor.session_id = "session-one"
        self.editor.review_file = None
        self.editor.sparse_targets = {"guides": []}
        self.editor.spec = {"session_id": self.editor.session_id, "registration": {}}
        self.request = {"op": "measure_sparse", "preview_ref": "current", "measurement_detail": "points"}

    def test_exact_read_uses_the_configured_session(self):
        spec = self.editor._request(self.request, self.editor.session_id)
        self.assertEqual(spec, {**self.request, **self.editor.spec})

    def test_mixed_selection_and_future_stroke_arguments_fail(self):
        for extra in ({"scope_ref": "old"}, {"target_id": "another"}, {"strength": "moderate"},
                      {"measurement_detail": "summary"}, {"target_completion": "allow_half"},
                      {"operation_id": "would-save"}):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "current_sparse_review_requires_only"):
                self.editor._request({**self.request, **extra}, self.editor.session_id)

    def test_wrong_session_and_saved_review_stay_outside_the_live_route(self):
        with self.assertRaisesRegex(ValueError, "session_is_not_editable"):
            self.editor._request({**self.request, "session_id": "session-two"}, self.editor.session_id)
        self.editor.review_file = {"saved": "review"}
        with self.assertRaisesRegex(ValueError, "saved_review_is_read_only"):
            self.editor._request(self.request, self.editor.session_id)
