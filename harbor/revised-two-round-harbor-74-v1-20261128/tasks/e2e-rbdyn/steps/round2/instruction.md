## Task Description

Complete the second phase of the RBDyn narrow-slice implementation: implement the postponed inverse-dynamics identification regressor and retire the public configuration-only single-joint integration operation.

The first phase supplies inertia conversion utilities, IDIM storage, geometric Jacobians, Coriolis factorization, and numerical integration. It deliberately leaves `IDIM::computeY` and `IDIM::sComputeY` unfinished. Implement those methods in `src/RBDyn/IDIM.cpp`, and make the integration change in `src/RBDyn/NumericalIntegration.cpp`.

These are separate changes: regressor computation becomes available, while the specified public single-joint configuration update becomes unavailable. Whole-model integration must remain functional. Preserve the C++17 build, installed public headers, and existing static-library linking boundary.

## Requirement Changes

**Implement the deferred IDIM regressor.** `computeY(mb, mbc)` must fill the inertia-linear inverse-dynamics matrix `Y`, with `mb.nrDof()` rows and `10 * mb.nrBodies()` columns. For the current kinematic state, `Y() * multiBodyToInertialVector(mb)` must recover the generalized joint torques produced by inverse dynamics under the original inertia-only regressor contract; this change does not add an external-force extension.

Use the current `mbc.bodyVelB`, `mbc.bodyAccB`, `mbc.parentToSon`, and `mbc.motionSubspace`. Velocities and accelerations are expressed in body-fixed frames, and body accelerations already include gravity. The caller is responsible for populating these fields through forward kinematics, forward velocity, and inverse dynamics or equivalent computations. The regressor depends on motion and tree topology, not on the chosen body inertia values.

Each body's ten inertial parameters retain the ordering `[m, m*h_x, m*h_y, m*h_z, I_xx, I_xy, I_xz, I_yy, I_yz, I_zz]`, with inertia expressed at the body origin. Concatenate these vectors in model body order. Account for acceleration, velocity-dependent, and gravity contributions, including contributions to ancestor joints. Support first computation from default empty IDIM storage and repeated evaluations at successive states, including zero motion; do not retain stale matrix contributions.

Implement `sComputeY` as the checked entry point. Before delegating to `computeY`, it must perform the original `checkMatchParentToSon`, `checkMatchBodyVel`, `checkMatchMotionSubspace`, and `checkMatchBodyAcc` checks from `RBDyn/util.hh`, preserving their existing rejection behavior.

**Retire only the public configuration-only single-joint operation.** For `Joint::Rev`, `Joint::Prism`, `Joint::Cylindrical`, `Joint::Planar`, `Joint::Spherical`, and `Joint::Free`, a valid, correctly sized call to public `rbd::jointIntegration` with positive duration and explicitly supplied precision must throw `std::domain_error` before modifying `q`. The configuration must remain exactly unchanged. Exception text is unspecified.

Keep the installed declaration and linkable public symbol. This is retirement of the public operation, not removal of these joint types or their integration mathematics. Do not broaden the retirement to other entry points or add new malformed-input, validation-order, or internal-call restrictions.

## Features to Preserve

- Preserve synchronized whole-model `integration` and `sIntegration` for every supported joint type. They must continue updating configuration using the current velocity and constant acceleration, then updating velocity as `alpha += alphaD * step`, independently of the rejecting public configuration-only entry point.
- Retain scalar and cylindrical second-order configuration updates, coupled planar rotation and translation, spherical quaternion integration, and free-joint rotation and translation, including acceleration-dependent motion. Preserve existing constant-speed and constant-acceleration accuracy and agreement between full-step and subdivided integration, with kinematic refreshes where required.
- Preserve `sIntegration`'s original checks and successful configuration-and-velocity updates. A malformed per-joint revolute configuration size must still raise `std::domain_error`; this change adds no broader malformed-input guarantees.
- Keep standalone SO(3), quaternion, and Magnus helpers available with their existing conventions, tolerances, and warning behavior. In particular, `SO3Integration` must retain its quaternion-exponential result and `false` flag for zero angular acceleration. Quaternion configuration storage remains in `w,x,y,z` order.
- Preserve `IMPhi`, inertia conversions, checked inertia-vector sizing, body-vector concatenation, and IDIM storage constructors and accessor. The default constructor initially has empty storage; the model constructor creates zero-initialized storage of the required dimensions.
- Preserve the original Coriolis and Jacobian contracts, including Jacobian construction and paths, submodels, frames, derivatives, translation and vector-offset operations, full-model projection and expansion, velocity and normal-acceleration helpers, caller-supplied-frame overloads, and checked wrappers. Do not redesign unrelated APIs.

## API Contract

Retain the existing installed declarations and public interfaces:

- `void rbd::IDIM::computeY(const rbd::MultiBody & mb, const rbd::MultiBodyConfig & mbc)`: computes the current regressor in internal storage.
- `void rbd::IDIM::sComputeY(const rbd::MultiBody & mb, const rbd::MultiBodyConfig & mbc)`: performs the four original matching checks before computing the same result.
- `const Eigen::MatrixXd & rbd::IDIM::Y() const`: remains the read-only accessor for that storage.
- `void rbd::jointIntegration(Joint::Type type, const std::vector<double> & alpha, const std::vector<double> & alphaD, double step, std::vector<double> & q, double prec)`: remains callable and linkable, but rejects calls in the retired scope with `std::domain_error` and unchanged `q`.
- `void rbd::integration(const MultiBody & mb, MultiBodyConfig & mbc, double step, double prec)` and `void rbd::sIntegration(const MultiBody & mb, MultiBodyConfig & mbc, double step, double prec)`: retain complete-state integration and their existing default precision of `1e-10`. Preserve the same default precision on `jointIntegration`.
- `std::pair<Eigen::Quaterniond, bool> rbd::SO3Integration(const Eigen::Quaterniond & qi, const Eigen::Vector3d & wi, const Eigen::Vector3d & wD, double step, double relEps, double absEps, bool breakOnWarning)`: retains its quaternion-and-flag return shape and existing omitted-argument behavior.

Existing downstream callers must continue to compile and link against these interfaces. Express the retirement through runtime rejection at the specified public boundary, not by removing symbols or altering installed headers.
