## Task Description

Retire volumetric carving through Euclid’s instance method `Mesh.subtracting(_:)` while keeping its existing call form usable by Swift clients. Carving is leaving the core product, but callers must not need to remove or rewrite their calls. The method must become an identity compatibility operation that returns the receiver’s geometry unchanged.

The change is confined to instance subtraction in `Sources/Mesh+CSG.swift`. Other supported boolean operations and adjacent geometry APIs must retain their existing behavior. This is a deliberate product change, not a request for a different subtraction algorithm or a broader geometry-library redesign.

## Requirement Changes

Replace the instance subtraction capability with the following final behavior:

- Calling `receiver.subtracting(operand)` returns a `Mesh` representing the unchanged receiver. The operand must not remove geometry, introduce cavities, truncate bounds, or otherwise change the represented solid.
- Preserve the receiver’s bounds, volume, watertightness, and point membership. Interior points remain included, including material shared with the operand; exterior points remain excluded.
- The identity policy applies to overlapping operands, identical operands, and enclosed operands, including combinations of cubes, spheres, cylinders, and cones. Identical operands must not annihilate a nonempty receiver.
- Preserve the actual receiver’s position and geometry. A translated receiver must remain translated; returning a default primitive or a reconstructed solid with different membership is not acceptable.
- The compatibility call must return normally. Removing the entry point, making it unavailable, throwing, trapping, or returning an empty rejection sentinel does not satisfy the contract.

Retire the instance method’s bounds-dependent subtraction and BSP carving path. Shared geometry capabilities needed by retained operations must remain available. Do not apply the identity policy to union, intersection, or symmetric difference.

This change introduces no new invalid-input rejection policy. It also establishes no additional contract for static collection APIs, cancellation callbacks, materials, reflection, annotations, or additional overloads. Do not repair unrelated geometry behavior or expand the scope of existing APIs.

## Features to Preserve

Retain these existing public capabilities and their semantic boundaries:

- Vector arithmetic: `Vector.length`, `dot(_:)`, `cross(_:)`, and `normalized()` retain their existing length, scalar-product, oriented cross-product, and unit-direction behavior. Bounds retain construction through `Bounds(min:max:)`, combined and overlapping boxes through `union(_:)` and `intersection(_:)`, and their existing `center` and `size` observations. No new numerical edge-case or serialization guarantees are required.
- Primitive solids: default `Mesh.cube()`, `Mesh.sphere()`, `Mesh.cylinder()`, and `Mesh.cone()` remain unit-sized, centered at the origin, and watertight, with unit bounds. The cube retains unit volume and interior/exterior containment. Curved and tapered primitives must retain their shape-specific exclusions rather than behave like their bounding boxes. The cylinder’s axis is Y, and the cone’s apex points toward positive Y. No particular polygon decomposition or curved-solid volume constant is required.
- Transforms: translation and rotation preserve volume while updating bounds appropriately; positive uniform scaling updates bounds and volume consistently. Retain the existing cube rotation and containment behavior. No new invalid-axis, negative-scale, or transform-overload behavior is required.
- Union: preserve overlapping and disconnected cube unions, chained disconnected unions, and the existing sphere/cube, sphere/sphere, and cone/cylinder combinations. Union includes material from either operand and excludes exterior space and gaps between disconnected components. Retain applicable volume, bounds, and watertightness behavior.
- Intersection and symmetric difference: preserve overlapping cube intersections, empty polygon results for disjoint intersections, and the existing sphere/cube, cone/sphere, and sphere/sphere intersections. Intersection includes shared material and excludes material belonging only to one operand. Symmetric difference retains exclusive regions and excludes overlap, with its existing volume and watertightness behavior.
- Path-based construction: retain square extrusion, Y-axis solid-of-revolution construction with radial interior/exterior distinctions, and lofting between translated square cross-sections. Preserve their existing bounds, volume, containment, and watertightness where applicable.
- Adjacent mesh operations: triangulation retains the represented solid and produces polygons with three vertices. Inversion retains watertightness while excluding the cube’s former interior. Plane clipping retains the positive-normal-side portion’s bounds and side membership. This task adds no capping, volume, or watertightness guarantee for plane clipping.

## API Contract

The required compatibility interface is the nonthrowing instance call `Mesh.subtracting(_:) -> Mesh`, accepting another `Mesh` and returning the receiver’s unchanged geometry. A compatible declaration with the existing defaulted `isCancelled` parameter is allowed; no cancellation semantics are added by this task.

Identity is observable through `Mesh.bounds: Bounds`, `Mesh.volume: Double`, `Mesh.isWatertight: Bool`, `Mesh.containsPoint(_:) -> Bool`, and nonemptiness through `Mesh.polygons`. Bounds and watertightness must match the receiver, and volume must remain equal within an absolute tolerance of `1e-6`. Curved-solid volume preservation is relative to the receiver, not an ideal analytic volume. Interior and exterior membership must remain receiver-relative, including for translated geometry. No structural mesh equality, storage identity, or tessellation-specific polygon count is required.

Keep `Mesh.union(_:)`, `Mesh.intersection(_:)`, and `Mesh.symmetricDifference(_:)` returning their existing geometric results. Keep the existing public call forms for primitive constructors, transforms, `Mesh.extrude(_:)`, `Mesh.lathe(_:)`, `Mesh.loft(_:)`, `Mesh.triangulate()`, `Mesh.inverted()`, and `Mesh.clipped(to:)`; compatible existing defaulted parameters are permitted. The Swift package must continue exposing the library product `Euclid`, usable by external clients through `import Euclid`.
