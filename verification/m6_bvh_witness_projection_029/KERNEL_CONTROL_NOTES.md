# 029 D kernel control contract

A is the complete `ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6` source checkout.
O applies the unchanged 024 ordering patch (`77a18268…87dcef`). D starts from A,
changes only `surface_proximity.py`, and does not contain O, T, bounded scan,
representatives, new trees, early heap termination or a new solver path.

The only existing function changed by D is `_nearest_tree`. It retains the
original queue keys and serial order, node/leaf ordering, AABB and triangle-plane
tests, exact narrow phase, canonical `(i,j)` comparison, budgets and publication.
The projection filter occurs after the original leaf AABB and plane tests.

`witness_projection_completed_exact` increments only after `_nearest_pair`
returns successfully. The first filter opportunity is after 64 completed calls,
before an otherwise eligible 65th call. Linear queries and zero-distance bests
never create a direction or projection dictionaries. A `None` projection means
not yet attempted for this actual best; `False` means its local proof was refused.
Every replacement of the actual best, including an equal-distance earlier source
pair, immediately invalidates that state and both maps. Maps are query-local.

`_WitnessProjection.from_best(best,budget)` derives a positive scalar multiple of
`point_b-point_a` from the original descriptor:

- `points`: `b-a`;
- `face`: signed original normal, using height and original reverse flag;
- `edge`: `(start-point)*squared + delta*parameter`, with the reverse sign;
- `edges`: `(b-a)*denominator + v*t - u*s`.

Denominators must be positive. The axis is reduced by the positive component GCD.
Construction arithmetic is conservatively checked before multiplication/addition
against 256 bits; the reduced axis has at most 128 bits per component. Subsequent
dot products, sums, differences, norm and upper-bound products use a 512-bit local
cap. These caps are also limited by the unchanged 4096/8193 global limits.
Conservative addition reserves a carry bit and multiplication reserves the sum
of operand bit lengths, even when cancellation or leading bits could fit.
Refusal skips this proof and continues original exact work.

For actual best squared distance `N/D`, the state stores
`cutoff=isqrt(floor((axis·axis)*N/D))`. Each native prepared triangle's exact
projection extrema are cached by its input face row on its respective side.
Degenerate prepared hull endpoints give exactly the same interval as the three
original collinear/repeated vertices. The filter prunes only `gap > cutoff`.
Consequently equality, rational floor equality and earlier canonical ties remain.

Before attempting a new direction and first comparison, the original remaining
work allowance must be at least 100 units. An existing direction's comparison
requires 50 units. Insufficient allowance records a deferral and enters the old
exact path. These are conservative local reserves, not a new limit or debit:
individual operations still charge their actual units and there is no refund.
Construction costs at most 50 units, and a complete uncached pair comparison at
most 49. One additional epoch-release unit is charged when an accepted direction
creates its maps, covering release on replacement or query return; subsequent
invalidation is diagnostic only. Thus the first attempt costs at most 100 and a
later test at most 49. Original deadline and exact-path budget behavior remain.

Private diagnosis API:

- State: `.best`, `.axis`, `.norm_squared`, `.cutoff`, `.epoch`, `.intervals`.
- Methods: `.from_best`, `.interval(side,row,triangle,budget)`,
  `.prunes(i,j,a,b,budget)`; symbolic helper `_wp_descriptor_direction`.
- Counters under `work`: `witness_projection_completed_exact`,
  `direction_builds`, `directions`, `descriptor_components`, `arithmetic`,
  `tests`, `cache_lookups`, `cache_hits`, `intervals_built`, `vertex_dots`,
  `pruned_pairs`, `invalidations`, `descriptor_skips`, `zero_axis_skips`, and
  `local_limit_skips`, `budget_deferrals`, `epoch_release_units`, all prefixed
  `witness_projection_`.
- Charged counters use the original `_Work.tick`, exposing checkpoints named
  `surface_proximity_` plus the full counter name. Cache hits and proof refusals
  and invalidations are diagnostic counts following an already charged
  lookup/build/arithmetic or prepaid epoch release. Allowance deferrals do not
  spend optional proof work.

Original work/deadline errors are never caught by the local-proof refusal path.
There is no retry, budget reset or new global limit. Additional proof work can
consume the original budget; a new UNKNOWN in a fixed validation denominator must
be retained and judged by the batch gate rather than hidden.

Local preflight: 83 synthetic checks passed without actual asset input, Blender
or performance runs. They exercised real `points/face/edge/edges` descriptors,
positive parallelism against exact rational `_witness` deltas, strict equality,
63/64/65 completion gates using original checkpoints, unchanged linear routes,
canonical A/O/D results, conservative 256-bit refusal, 99/100 and 49/50 remaining
work boundaries, and 51/49 maximum construction/comparison units in the synthetic
descriptor fixtures. The initial draft and raw hashes are retained under
`private/drafts/`; the pre-attempt work reserve is a preregistered implementation
correction before any actual asset run. Independent controls
and product regression suites are owned separately; this note does not claim
their results or actual field qualification.
