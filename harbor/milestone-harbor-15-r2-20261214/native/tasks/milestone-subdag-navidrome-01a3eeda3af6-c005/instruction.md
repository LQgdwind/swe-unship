## Task Description

Replace automatic new-user library preselection in Navidrome’s `SelectLibraryInput` with an explicit, additive defaults action. Opening or updating a user form must not silently assign configured default libraries. Administrators must be able to add defaults deliberately without losing selections they have already made.

Confine production changes to `ui/src/common/SelectLibraryInput.jsx` and necessary English translations in `ui/src/i18n/en.json`. This is a form-input change only: backend default assignment, user validation, sidebar library selection, and library-selection hooks retain their existing boundaries.

## Requirement Changes

Retire automatic application of libraries marked `defaultNewUsers`. Mounting, completion of loading, arrival of library data, supplied-value synchronization, and changes to `isNewUser` must not automatically apply defaults or invoke `onChange`. An empty new-user input starts unselected even when default-bearing libraries are already available. Readiness and mode changes may reveal the explicit action, but must not assign libraries themselves.

Leaving and re-entering new-user mode must not restore cleared defaults. Passive rerenders, fresh empty supplied arrays, and refreshed library objects must not reapply defaults that were manually cleared. Subsequent individual interactions must not carry selections originating from the retired automatic initialization. Private initialization state and unused imports are not compatibility interfaces.

Preserve the adjacent form-input behavior:

- For multiple available libraries, retain the master checkbox before individual checkboxes and its translated select-all label. Preserve unchecked, fully checked, and partial-selection presentation, including Material-UI v4’s rendered `data-indeterminate` state. Selecting all from an empty or partial selection reports every available ID in displayed-library order; activating the master checkbox from full selection clears the selection.
- Individual row interactions update checked states, append newly selected IDs after existing selections, and remove deselected IDs while retaining the order of other selections.
- Supplied ID arrays and arrays of objects with `id` properties initialize the corresponding checked rows. Later nonempty supplied values synchronize silently without mutating caller-owned arrays or objects. Existing-user empty-array updates clear selection without a callback.
- Empty results retain “No libraries available” and no library checkboxes. A single library retains its individual toggle without a master checkbox.

Keep `LibrarySelectionField`’s translated label and helper text, value/callback forwarding, and error presentation only after the field is touched. Preserve its null-to-empty-array normalization, extraction of library IDs from an editing record when the input value is undefined, and preference for explicit input values. Preserve `UserEdit`’s form, permission-dependent inputs, and date fields: administrators retain username, name, email, and administrator controls; non-administrators retain name and email without the username input.

Keep `LibrarySelector` and the library-selection hooks within their existing semantic boundaries, including sidebar visibility and labels, dropdown interactions, master and individual selection, Redux dispatch payloads, accessible-library loading, API-error handling, and selection/filter results. The form change must not alter those APIs or backend library assignment.

## New Requirements

Provide an accessible button with the translated English label and accessible name “Add default libraries.” Show it only when `isNewUser` is true, loading has finished, and at least one available library has `defaultNewUsers` enabled. Hide it for existing users, during loading, with an empty list, and with a nonempty list containing no enabled defaults. False or absent flags do not identify defaults. Rendering or revealing the button must not change selection or invoke `onChange`.

Activation adds available default-library IDs to the current selection rather than replacing it. Retain existing selected IDs and their order, then append only missing defaults in displayed-library order. Do not introduce duplicate IDs, discard deliberate non-default selections, or add non-default libraries. Update checked rows to reflect the result. Support both ID-array and object-array supplied values without modifying caller-owned data.

When activation adds at least one ID, invoke `onChange` exactly once with the resulting ID array. When every available default is already selected, emit no callback. This includes the first activation with all defaults supplied through `value` and repeated activation after a successful addition.

Use the latest selection, including individual additions and removals, master-checkbox changes, and supported supplied-value synchronization. Activation after select-all is a no-op. Activation after clear-all restores only available defaults, not the previous full selection. Defaults cleared through checkboxes remain cleared through passive updates until another explicit activation restores them.

## API Contract

Retain the named export `SelectLibraryInput` from `ui/src/common/SelectLibraryInput.jsx`. Its `onChange` prop is a required callback. The `value` prop accepts an array of library IDs or an array of objects with `id` properties and defaults to `[]`. The boolean `isNewUser` prop defaults to `false`. Selection callbacks contain ID arrays even when supplied values contain objects.

Continue obtaining available libraries and loading state through the existing react-admin `useGetList` boundary for the `library` resource, retaining the all-library request and ascending name ordering. Displayed-library order determines select-all results and newly appended defaults.

Passive lifecycle and synchronization operations emit no selection callbacks. Explicit row and master-checkbox interactions retain their existing callback behavior; defaults activation follows the addition-versus-no-op rules above. No separate operation return value or error channel is introduced. Empty lists and missing `defaultNewUsers` properties are ordinary supported cases. Do not broaden direct `SelectLibraryInput` normalization or exception behavior beyond the supported array formats; null normalization remains at `LibrarySelectionField`. No particular button import style or explicit DOM role attribute is required beyond the accessible action and retained interactions.

Preserve `validateUserForm`’s error-object contract. Administrators are exempt from the library requirement. Non-administrators require a nonempty supported library selection, represented by library IDs or record library objects; missing or empty selections retain the translated library-required error on `libraryIds`. The explicit action does not relax this validation.

Preserve the hooks’ distinction from form selection: no explicit sidebar selection resolves to all accessible libraries; explicit selections remain selected ID arrays. Filtering retains its existing empty-object boundary for no accessible libraries or a single accessible library, and its `libraryIds` filter for multiple accessible libraries. Membership checks retain their existing handling of inaccessible, null, and undefined IDs. Backend default assignment and administrators’ automatic library access remain unchanged.
