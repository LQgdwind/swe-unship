## Task Description

Retire the documented world-level raycasting capability from the TypeScript collision library. `CollisionWorld` should continue to support collision detection and response, while applications implement directional-selection policies using the separately exported geometry helpers.

Keep `CollisionWorld.castRay(start, end, allow?)` callable as an explicit rejection boundary. Supported ordinary calls must synchronously throw an `Error` with the message exactly `CollisionWorld.castRay is no longer supported`. A removed query must not look like an ordinary ray miss.

This is a narrowly scoped capability deletion, not a geometry rewrite. Preserve the public entry point at `/app/src/index.ts`, body construction, collision workflows, and existing intersection mathematics. Do not repair unrelated discrepancies or broaden existing behavior.

## Requirement Changes

Replace the documented `castRay` querying operation with synchronous rejection. This covers ordinary numeric-vector calls involving supported disc, rectangle, polygon, segment, and polygon-approximated oval bodies, with or without the optional `allow` predicate. Calls that formerly found an intersection or completed normally without a hit must reject through the same diagnostic boundary.

The entire world-managed querying capability is retired; no hit-selection or filtering behavior remains supported through `castRay`. Keep the world constructible and the method callable. Removing the method, returning `undefined`, preventing body construction, or breaking module loading is not an acceptable substitute.

The deletion concerns this documented public method only. It does not require changes to undocumented inherited methods or preservation of any particular internal ray object, helper module, import alias, or unused implementation. No new exported exception class or exact function-reflection signature is required. Whether the optional predicate executes is not prescribed. No additional malformed-input or degenerate-ray contract is introduced.

## Features to Preserve

Preserve the existing non-ray public APIs and their established semantic boundaries:

- Keep `Disc`, `Rect`, `Poly`, `Oval`, `Segment`, and `Dot` exported, along with their world factories. Factories construct, insert, and return bodies; independent public construction remains supported. Discs retain position accessors and radius-based unpadded AABBs. Default rectangles are corner-anchored, centered rectangles have centered bounds, and dimension setters resize them. Polygon points remain relative to position; empty polygons reject construction, while single-point polygons remain allowed. Preserve convexity and simplicity inspection. Empty dot coordinates default to the origin.
- Preserve direct and factory-created segments, world-coordinate endpoint getters, and assignments to `start` and `end`. Preserve direct and factory-created ovals, exposed `radiusX` and `radiusY`, and ordinary overlap between coincident ovals with explicit radii. Do not introduce exact oval tessellation or vertex-count requirements.
- Preserve position, angle, movement, centering, and scaling behavior. Disc scaling remains uniform even with a differing second scale argument. Polygon scaling supports independent axes and uses original geometry rather than accumulating previous factors. Live polygon centering and centered rectangle resizing remain functional. Deferred transforms mark bodies dirty until `update()` refreshes them. Direct radius mutation retains its need for reinsertion before broad-phase enumeration uses enlarged bounds.
- Preserve ordinary overlap detection for the established disc, rectangle, convex, concave, oval, and rotated-body cases, including disjoint results and inclusive touching. Responses retain penetration magnitude, translation vector, unit normal, body identities, and containment flags. Disc penetration reflects geometric depth and direction; coincident identical discs remain mutually contained.
- Preserve collision-group filtering and the existing `resolveAll`, `resolveOne`, and `resolveArea` traversal boundaries. Incompatible groups suppress collision callbacks despite geometric overlap. With a callback that returns `undefined` and therefore allows traversal to continue, an isolated compatible pair of dynamic bodies is reported in both ordered directions by `resolveAll`. `resolveOne` checks the supplied body against neighbors without duplicating a single neighbor report. Preserve callback-controlled early termination: a truthy callback result stops the relevant traversal. Do not turn these APIs into unconditional exhaustive enumeration. Area queries retain their existing spatial restriction and use current indexed bounds.
- Preserve `pushApart`, including dynamic-body separation from static walls and the subsequent update-and-detection workflow reporting zero penetration. Static non-trigger bodies remain unmoved. Triggers still detect collisions but do not resolve through separation movement. Translation contributions from multiple overlaps accumulate, so equal opposing contributions can cancel.
- Preserve deduplicated `contactPoints` results for tangent discs, disc-to-rectangle tangency, polygon corner touches, and multiple boundary intersections involving concave polygons. Point emission order remains unspecified.
- Preserve readable body flags and verbatim `userData`, including falsy values; absent data remains `undefined`. Keep angle conversion, collision-group, and containment helpers available.

## API Contract

`CollisionWorld.castRay(start, end, allow?)` remains accessible through `/app/src/index.ts`. For the supported ordinary calls described above, it has no normal return result: it synchronously throws an `Error` whose message is exactly `CollisionWorld.castRay is no longer supported`, including when the former query would have missed.

Keep the independent intersection exports usable with their existing structural arguments and numerical behavior:

- `intersectSegments(line1, line2)` accepts vector `start` and `end` fields and returns a crossing vector or `undefined`. Preserve finite, inclusive endpoint mathematics and parallel misses.
- `intersectSegmentDisc(line, disc)` accepts `{ pos, r }` disc geometry and returns an array of boundary-intersection vectors, retaining geometric chord intersections without an ordering guarantee.
- `intersectDiscDisc(discA, discB)` retains its existing array result and geometric intersection coordinates, without an ordering guarantee.
- `intersectPolys(polyA, polyB)` accepts `{ pos, calcPoints }`, with points relative to position. It returns deduplicated boundary intersections, an empty array for disjoint polygons, and one point for an isolated corner contact.

Retain `overlaps(a, b, response?)` as a boolean collision query. Without an explicit response, it uses `world.response`. Preserve the existing optional-response boundaries of collision enumeration and separation. Enumeration retains its boolean, short-circuiting behavior rather than gaining a new exhaustive-reporting or collision-count return contract; its default callback returns true.

`groupBits(category, mask?)` retains a mask default equal to the category. `canInteract(a, b)` returns a boolean requiring each category to intersect the other body's mask. Retiring ray predicates does not alter collision filtering.

Keep `discInPoly`, `dotInPoly`, `polyInPoly`, and `discOutsidePoly` with their existing boolean semantics. Containment arguments remain contained-then-container except `discInDisc(outer, inner)`, which remains outer-then-inner. Preserve the distinction between full containment, boundary crossing, and complete outside-ness. Do not change intersection or touching behavior to implement ray rejection.
