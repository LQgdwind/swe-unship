## Task Description
Continue the JavaScript `planar-boolean` library for boolean operations on planar polygons and multipolygons using a sweep-line clipping algorithm. The previous round implemented union, intersection, and XOR; the original difference operation and its implementation were deliberately deferred. This update restores difference while retiring geometric results from the public XOR operation.

The finished library must support union, intersection, and subject-minus-clips workflows, returning normalized MultiPolygon geometry. Keep the existing build, packaging, numerical robustness, input normalization, and output topology requirements. XOR remains a callable public member so callers receive a precise migration error rather than a missing-function failure.

## Requirement Changes
Restore `planarBoolean.difference(subjectGeom, ...clipGeoms)` with its complete geometric behavior. The first argument is the subject; subtract the union of every subsequent clipping argument. Each positional argument can independently be a Polygon or MultiPolygon. Apply clipping to every component of a MultiPolygon subject, and resolve overlapping components within each input according to the existing normalization rules.

Difference must handle overlapping, touching, repeated, disjoint, and nested clipping regions without changing their set meaning. Duplicate clips do not cancel one another. Clips outside the subject leave it unchanged; clips may create holes, open existing holes into the exterior outline, split the subject into separate polygons, or remove it entirely. Existing subject holes remain excluded. With only a subject argument, return its normalized geometry with internal overlaps resolved.

Empty geometry participates according to the same set semantics: an empty subject produces `[]`, and empty clips remove nothing. Empty and other zero-area rings contribute no area, whether encountered in subject or clipping geometry. An empty exterior ring cannot acquire filled area from its interior rings. Continue to process nonempty components alongside empty components.

Retire geometric computation through the public `planarBoolean.xor(geom, ...moreGeoms)` interface while retaining that member as a function. For one or more originally supported Polygon or MultiPolygon arguments, it must synchronously throw a JavaScript `Error` whose message is exactly `XOR operation is no longer supported`, rather than return geometry. This includes single-argument calls and a call whose sole argument is the empty MultiPolygon `[]`.

This retirement introduces no new rejection contract for zero-argument XOR calls or malformed XOR inputs. It does not prescribe an exception subclass, private operation API, helper organization, or a prohibition on effect-free private computation. Do not widen the retirement to union, intersection, or difference.

## Features to Preserve
Preserve union as the region covered by at least one input and intersection as the region covered by every input. Both remain variadic and symmetric in their arguments. Their single-argument forms continue to normalize geometry, and empty intersections return `[]`. Restoring difference and changing XOR must not alter these operations or their existing numerical behavior.

For all geometry-producing operations, retain the following input rules:

- Rings may be open or self-closing, and their winding order does not determine whether they are exteriors or holes. Repeated positions are accepted and cleaned.
- Self-touching and self-crossing rings are interpreted using the non-zero winding rule, not even–odd filling. Member polygons of a MultiPolygon may touch or overlap; those overlaps are resolved in the result.
- Interior rings are subtracted from their exterior ring. Portions outside the exterior contribute nothing. A hole crossing the exterior boundary cuts its in-bounds portion into the outer outline; a hole touching the exterior only at isolated points remains a hole, subject to the output decomposition rules.
- Empty rings, rings with fewer than three distinct points, and collinear rings contribute no area and are discarded.
- Coordinate rounding continues to identify positions differing only within floating-point epsilon. Preserve stable behavior for nearly vertical or parallel edges and nearby intersection points without collapsing genuinely nondegenerate small polygons merely because their area is small.

Preserve the normalized output guarantees. Nonempty results contain non-overlapping, non-edge-sharing polygons. Exterior rings are counter-clockwise and holes clockwise. Rings are self-closing, have no repeated positions other than closure, and contain no superfluous collinear vertices. Rings neither self-touch nor self-cross; distinct rings may touch at points but may not cross, overlap, or share an edge. Holes remain within their exteriors.

Within one output Polygon, a hole may meet its exterior at at most one point. Where a would-be hole meets the exterior at multiple isolated points and filled pieces are joined only at those points, emit separate Polygons rather than retaining that multiply touching hole. Put the exterior first in each Polygon; subsequent hole order and the order of Polygons in a MultiPolygon are unspecified.

## API Contract
Coordinates are nested arrays of numeric `[x, y]` pairs. A Ring is an array of positions; a Polygon is `[exteriorRing, ...interiorRings]`; a MultiPolygon is an array of Polygons. Each geometry argument accepts either a Polygon or a MultiPolygon, with a Polygon treated as a one-member MultiPolygon.

The package default export exposes these callable members:

- `union(geom, ...moreGeoms)`: normalized union.
- `intersection(geom, ...moreGeoms)`: normalized intersection.
- `difference(subjectGeom, ...clipGeoms)`: normalized subject minus the union of clips.
- `xor(geom, ...moreGeoms)`: the synchronous retirement error described above for supported calls.

The three geometry-producing operations accept one or more arguments and always return a MultiPolygon, including `[]` for an empty region. Their single-argument calls return normalized geometry; the retired XOR operation does not retain that normalization behavior.

Keep ECMAScript-module `.js` source and an executable root-level `setup.sh` that compiles every source file into CommonJS under `build/`, with `build/index.js` as the entry point. Consumers import the default API from `planar-boolean`, resolved to that entry point. Use the preinstalled `splaytree` and `robust-predicates` runtime dependencies through bare imports; do not vendor or reimplement them. Implement the remaining library functionality from scratch.
