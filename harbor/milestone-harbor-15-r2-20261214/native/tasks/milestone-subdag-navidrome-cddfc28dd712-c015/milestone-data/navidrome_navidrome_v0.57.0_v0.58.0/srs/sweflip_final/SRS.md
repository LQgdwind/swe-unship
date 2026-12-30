## Task Description

Change Navidrome’s user-library form input so administrators deliberately apply default libraries instead of having form loading assign them. Update `SelectLibraryInput` in `ui/src/common/SelectLibraryInput.jsx` to retire implicit default selection and provide an explicit, translated action available in both new-user and existing-user forms.

This is a form-selection policy change, not a change to server-side assignment or authorization. Persistence-layer default assignment for regular users, automatic library assignment for administrators, library access checks, and existing scanner functionality remain outside its scope.

## Requirement Changes

Remove automatic default-library assignment from `SelectLibraryInput`. Mounting, completing loading, receiving choices after an empty catalog, and entering or re-entering new-user mode must not select defaults or invoke `onChange`. Keep accepting `isNewUser` for caller compatibility, without default-assignment side effects. Clearing a previously populated new-user value must clear the selection rather than initialize defaults. Switching through existing-user mode with an empty value must not cause defaults to be applied when returning to new-user mode.

Remove the new-user exception that ignores an explicitly empty value. In either mode, supplying a new `value=[]` after a selection is displayed must clear the displayed row checkboxes without invoking `onChange`. This includes selections made manually or through the explicit defaults action. Initial and replacement nonempty ID arrays and object arrays must continue to synchronize the displayed selection silently.

Preserve the surrounding input behavior:

- Individual library rows remain interactive. Selecting an unselected library appends its ID; deselecting a selected library removes its ID. Both actions update displayed checkbox state and emit the resulting ID array.
- The separate master checkbox remains absent with one available library and present with multiple libraries. It is unchecked with no selection, indeterminate with a partial selection, and checked when all available libraries are selected. Activation selects all from an empty or partial selection and clears all from a complete selection. Select-all payloads follow option order. The new defaults action must not replace or disable this capability.
- An empty catalog displays “No libraries available.” Populated catalogs display library names, and the empty message disappears when choices become available.

Retain the existing `LibrarySelectionField` integration: translated label and helper text, forwarding of the selection callback and value, normalization of a null field value to an empty array, extraction of IDs from record libraries when the input value is undefined, precedence of an explicit input value, and error presentation only when the field is touched.

Keep `UserEdit`’s existing form and permission-dependent rendering: administrator username and admin-status controls, name and email inputs, and the last-login, last-access, updated, and created date fields. Non-administrator users continue to receive name and email inputs without a username input.

Preserve `validateUserForm`’s existing library-validation boundary. Administrators do not require selected libraries. Non-administrators with a populated supported `libraryIds` or `libraries` array remain valid; missing or empty selections produce the translated `resources.user.validation.librariesRequired` error on `libraryIds`. Valid selections return an empty errors object. Do not alter precedence or introduce new validation cases.

The separate `LibrarySelector` and the existing `useSelectedLibraries`, `useLibraryFilter`, and `useIsLibrarySelected` APIs retain their current interaction and result semantics. Their global empty-selection behavior is not replaced by this form-input policy.

## New Requirements

Expose an accessible button named “Use default libraries” in both new-user and existing-user inputs. Resolve its label through `useTranslate`, using `resources.user.message.useDefaultLibraries` with English value “Use default libraries” in `ui/src/i18n/en.json`.

Activating the enabled button replaces—not merges—the current selection with exactly the IDs of currently available libraries whose `defaultNewUsers` flag is boolean `true`. False or missing flags do not qualify. Preserve current option order rather than independently sorting the selected IDs. Update the displayed checkboxes and invoke `onChange` exactly once with the replacement ID array.

The action must support a single default or multiple defaults and replace both manual selections and selections supplied as library objects, including in existing-user mode. Previously selected non-default libraries become unchecked.

Disable the button while `isLoading` is true or when no available library qualifies as a default, including an empty catalog. Attempting to activate a disabled button must neither invoke `onChange` nor change the displayed selection. Loading completion enables the action when qualifying defaults exist, but must not apply them automatically. After choices or default flags change, activation uses the latest loaded choices, not an initialization snapshot.

## API Contract

Retain the named export `SelectLibraryInput` from `ui/src/common/SelectLibraryInput.jsx` and its supported props:

- `onChange`: required callback receiving an array of selected library IDs. User clearing actions emit an empty array. The explicit defaults action emits IDs even when the supplied value contains objects.
- `value`: array of library IDs or library objects with `id` properties; defaults to an empty array. Initial values and supplied replacements synchronize displayed selection without callbacks. A newly supplied empty array clears the displayed selection in either mode.
- `isNewUser`: boolean, defaulting to `false`; remains accepted but does not trigger default assignment.

Continue obtaining choices through the existing react-admin `useGetList` boundary for the `library` resource, retaining all-library retrieval and name-ascending ordering. The current response’s option order governs explicit defaults and select-all payloads.

Selection callbacks represent user selection actions, not loading completion, choice arrival, mode transitions, or synchronization of a supplied value. The defaults action updates the local displayed selection immediately; a subsequently supplied empty value clears it silently.

No new malformed-value contract, conversion behavior, or error type is introduced. The direct component’s supported value domain remains the existing array representations; `LibrarySelectionField`’s null normalization does not expand that domain. Keep persistence-layer defaults, administrator library assignment, authorization, and the separate global library-selection interfaces independent of this UI policy.
