"""Let parameter-mode fallback reuse the sample tables it already paid to prove."""
from policies import ProjectionPolicy


class ParameterPolicy(ProjectionPolicy):
    def _point_certificate(self, i, j):
        if self.point is None and self.root is not None and self.root.ready and self.root.selected_error is None:
            n = self.root.numerators[self.current_index]
            self.point = self.root.sample_projections[n]
            self.counts["sample_projection_tables_reused_from_segment_preparation"] += 1
        return super()._point_certificate(i,j)


def build_policy(mode, case):
    if mode not in ("P","I"):
        raise ValueError("P or I policy required")
    return ParameterPolicy(mode,case,require_binary32=False)
