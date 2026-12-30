## Task Description

Retire browser-based layout stylesheet authoring in Typesetter while keeping the layout editor usable for layout inspection, content arrangement, and ordinary Area-text customization. Stylesheet authoring should belong to the site's theme deployment workflow rather than an interactive CMS workbench.

Apply this change to both `/index.php/Admin_Theme_Content/Edit` and `/index.php/Admin_Theme_Content/Edit/<layout>`. The default route must continue to open the configured default layout, and an explicitly selected existing layout must continue to open its own editing scene. Removing the entire editor or replacing it with an error page is not an acceptable substitute for retiring stylesheet authoring.

## Requirement Changes

The loaded layout editor must no longer expose an editable custom-stylesheet field or stylesheet code editor. This includes alternative writable stylesheet-authoring surfaces, not just the existing editor widget. Unrelated single-line controls, such as search or layout identification, are outside this removal.

Remove the browser-facing stylesheet workbench controls and help:

- Do not offer stylesheet Preview, Save, or Reset controls on either layout-edit route.
- Remove the workbench's Syntax label and its associated stylesheet-language help link. Unrelated documentation links elsewhere remain outside this change.
- Retire the stylesheet buffer and its associated unsaved-change navigation workflow. There is no remaining browser stylesheet buffer whose changes need protection.

Administrators must no longer be able to use the remaining layout-editor UI to author temporary stylesheet previews, replace saved stylesheet customizations, clear saved stylesheet customizations, or reset an unsaved stylesheet buffer. These removals do not require deleting existing saved customizations or changing their storage representation.

The former stylesheet-preview URL also has an explicit retirement response. Authenticated browser navigation to either layout-edit route with `cmd=PreviewCSS` and a valid `css` query value must display exactly `Browser stylesheet editing has been retired.` The submitted rule must not visually affect the rendered layout. Recognizable themed preview content must remain visible; a failed navigation, blank response, or generic error page does not satisfy this requirement.

## Features to Preserve

Keep the default layout editor's visible themed preview iframe, with recognizable rendered page content. Both default and explicitly selected layout scenes must remain usable after the stylesheet controls are removed.

The layout selector must still expose the current layout as a navigable choice. Following that choice must open the explicitly selected layout-edit route and display a usable preview. Additional layout choices are permitted; this behavior must not depend on having a secondary layout available.

Preserve the adjacent content-insertion interface. A visible Insert action in the layout preview must open the content chooser. Its Extra Content and Link Menus choices must remain available and usable, without restricting the chooser to those choices alone. Selecting Link Menus must reveal its menu-selection and menu-output controls. Selecting Extra Content must reveal its area-name input. Closing the chooser without submitting an insertion must leave the rendered output areas' content and visible order unchanged.

Preserve ordinary Area-text editing, including its Save and Cancel controls. A first customization must still save and appear in the corresponding homepage Area. Reopening an already customized Area through its original editing identity must show its current customized value, and saving a subsequent edit must make the newest text appear in that same Area rather than leaving the earlier customization displayed. Do not regress the existing correction that keeps subsequent edits associated with the original Area.

Save, Cancel, and other controls belonging to retained text-editing or content-insertion dialogs are not stylesheet workbench controls and must not be removed as part of this task. These preservation boundaries concern the described layout and Area-text workflows, not an expansion of every layout-management feature.

## API Contract

The public contract is browser-facing:

- `/index.php/Admin_Theme_Content/Edit` opens the configured default layout with its preview and layout-selection interface, but without the retired stylesheet-authoring UI.
- `/index.php/Admin_Theme_Content/Edit/<layout>` opens the selected existing layout with the same retirement behavior and retained preview/navigation capabilities.
- On both route forms, authenticated navigation with `cmd=PreviewCSS` and a valid `css` query value returns a visible retirement message alongside recognizable rendered layout content. The message is `Browser stylesheet editing has been retired.` Rendering must retain the affected element's ordinary appearance rather than applying the submitted preview rule. The message and rendered content may appear in the visible top-level response or a visible preview frame.
- Existing Area-text editing at `/index.php/Admin_Theme_Content/Text` retains its first-save and subsequent-save persistence behavior.

No new PHP or JavaScript callable signatures, response status codes, storage formats, or filesystem APIs are prescribed. Inactive hidden controls or unused handlers need not be removed solely to meet the visible UI contract. Behavior of hand-crafted POST requests that cannot be submitted through the remaining public UI is outside this task's scope.
