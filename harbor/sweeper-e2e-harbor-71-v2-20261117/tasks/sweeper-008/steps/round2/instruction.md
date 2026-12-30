## Task Description

Custom site variables are moving to centrally managed configuration. Freeze administrator-driven creation, value updates, and deletion in the authenticated Site Variables interface under `/index.php/admin/extend/variables`.

Keep the list and legacy forms available for inspection and bookmarked workflows. Their mutation controls must remain usable, but every supported attempted mutation must return an explicit visible explanation: “Site variables are read-only.” Existing configuration must remain unchanged. Disabling the controls, making the forms unreachable, or silently ignoring submissions does not satisfy this change.

The affected production surface is the variable routes in `anchor/routes/variables.php`, the views under `anchor/views/extend/variables/`, and their English messages in `anchor/language/en_GB/extend.php`. This task changes the administration workflow, not the configuration-management mechanism itself.

## Requirement Changes

Retire creation through the existing add form. Save must still submit normally, but it must return to the variables list with the read-only notice and create no entry. This response applies to available nonempty names, empty names, and names already used by existing variables. Creation validation must not take precedence over the freeze: empty-name and duplicate-name submissions must show the read-only notice rather than “Please enter a unique name” or “Name is already in use”.

These rejected submissions must leave the configuration intact. In particular, empty-name submissions must not add an empty-name entry, and duplicate-name submissions must neither overwrite an existing value nor add another entry. Existing names, values, entry counts, and multiplicity must remain unchanged, including after reloading the list.

Retire persistent value updates through the existing edit form. With the current Name retained and a different Value entered, Update must return to the variables list with the read-only notice. Reopening the same variable must display its previous value, not the attempted replacement. A missing persistence change without the notice is not sufficient.

Convert Delete into an explanatory, non-destructive compatibility action. Clicking the existing link must open no deletion-confirmation dialog. It must return to the variables list with the read-only notice and leave the variable present. Direct browser navigation to that existing variable’s delete URL must have the same result. In both cases, reloading the list and reopening the variable must still show the variable and its unchanged value.

## Features to Preserve

Preserve the authenticated Site Variables list, its visible existing-variable names and values, and navigation from an entry to its corresponding edit URL. Keep the “Create a new variable” link available.

The creation form must remain reachable with initially empty Name and Value fields, a usable Save button, and a Cancel link. Entering local form contents and choosing Cancel must return to the list without creating an entry; that entry must also remain absent after reload.

An existing variable’s edit form must initially display its current Name and Value, its corresponding visible template snippet, and available Update, Cancel, and Delete controls. Preserve the snippet’s displayed PHP call to `site_meta` using the variable’s displayed name. This requirement concerns display only, not execution of a public theme helper.

Cancel on the edit form must return to the variables list without saving locally entered changes. Reopening the variable must show its original value. The retained forms are compatibility and inspection surfaces, not an alternative means of writing configuration.

## API Contract

The public boundary for this change is the authenticated browser interface. Preserve the existing access protections and these routes:

- `GET /index.php/admin/extend/variables` displays the Site Variables list and its navigation links.
- `GET /index.php/admin/extend/variables/add` displays the creation form. Submitting Save to this route returns to `/index.php/admin/extend/variables`, visibly displays “Site variables are read-only.”, and performs no creation.
- `GET /index.php/admin/extend/variables/edit/<existing-variable-key>` displays the existing variable’s inspection form. Submitting Update with its existing Name and a replacement Value returns to the list with the same notice and leaves the stored value unchanged.
- `GET /index.php/admin/extend/variables/delete/<existing-variable-key>` returns to the list with the same notice and performs no deletion, whether reached through Delete or direct navigation.

The Name and Value form fields retain their existing submitted names, `key` and `value`. Cancel from either form returns to the list without submitting a mutation.

This contract does not define renaming behavior or behavior for nonexistent variable keys. It does not require particular internal PHP callable signatures, storage representations, handler organization, or exact DOM layout. Do not broaden the change into Site Settings, custom-field creation, page types, theme configuration, unrelated metadata, or general database behavior.
