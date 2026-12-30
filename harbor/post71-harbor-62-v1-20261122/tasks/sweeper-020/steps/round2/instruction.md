## Task Description

Simplify changedetection.io’s browser watch editor for deployments that manage advanced fetching configuration outside the web interface. For watches using the `text_json_diff` editor at `/edit/<uuid>`, remove six advanced per-watch request controls while retaining backend selection, ordinary watch editing, and custom-recheck-interval validation.

The removal boundary is the rendered browser watch-edit form. The editor must remain a working configuration page, not an empty or broken page that merely lacks the retired controls. Keep the Request tab alongside the usable General and Filters & Triggers tabs and the Save action.

This task does not define changes to non-editor APIs, datastore configuration, fetching-engine capabilities, migrations, or stored request overrides. It does not require deleting shared form definitions or request configuration used outside this editor.

## Requirement Changes

Remove the following editable controls from the rendered `text_json_diff` watch-edit form:

- HTTP request method selection, named `method`.
- Request body entry, named `body`.
- Custom request-header entry, named `headers`.
- Per-watch browser extraction delay, named `webdriver_delay`.
- Pre-extraction JavaScript entry, named `webdriver_js_execute_code`.
- Ignore status codes, named `ignore_status_codes`.

No `input`, `textarea`, or `select` bearing any of these names may remain anywhere in the form. This includes hidden inputs, disabled controls, inactive tabs, and collapsed advanced sections. Merely hiding or disabling these controls does not satisfy their retirement.

Their absence must hold immediately on the initial editor page, before any tab or backend interaction. It must also hold after backend selection and tab navigation, after saving and reopening each required backend choice, and when an invalid custom interval causes the editor to render again. Selecting WebDriver must not restore either browser-specific retired control.

Retain the backend selector rather than removing the Request tab with its advanced controls. Basic, WebDriver, and System settings default must remain available and independently persist through an ordinary save and reopen. Additional backend choices are allowed; no new initial backend default is prescribed.

## Features to Preserve

Preserve the normal styled watch-list interface, add-watch form, watch creation, and listing-to-editor navigation. A newly created `text_json_diff` watch must remain editable through its listing entry.

The following retirement-adjacent editing workflows must continue to work:

- General exposes editable URL and title fields. Valid literal changes save successfully and remain present after reopening. The updated listing entry’s Edit link must open the same watch, rather than creating or selecting another watch. This identity requirement is independent of URL fragments.
- Request exposes the retained backend choices. Saving a choice and reopening the watch retains its selected state. Configuration persistence must not depend on a successful outbound fetch or connection to a remote browser.
- Filters & Triggers exposes Ignore lines containing. A plain literal entry saves successfully and remains present when the same watch is reopened and that tab is revisited. This is an editor-persistence requirement, not a new downstream filtering-execution guarantee.
- General retains the global/custom interval selection and the Weeks, Days, Hours, Minutes, and Seconds fields. A valid positive custom-minute interval with the other units empty or zero saves without an interval-validation error. Reopening retains the custom selection and saved interval values.
- After saving a valid custom interval, switching back to global interval settings saves successfully and remains selected after reopening. No new initial interval default or scheduler cadence is specified.

Preserve rejection atomicity for invalid custom intervals. When global interval settings are not selected and all interval units are empty or zero, Save must reject the submission visibly while keeping the user in the watch’s edit flow. The visible diagnostic must include `At least one time interval`, and there must be no `Updated watch.` confirmation or equivalent successful-update message.

Rejected submissions must not overwrite the previously saved watch configuration, including accompanying title edits. Leaving the rejected submission and freshly reopening the watch must show its previously saved URL, title, custom/global selection, and interval values. No particular diagnostic container, placement, unique occurrence, or validator implementation is required.

## API Contract

The relevant browser interface is `GET /edit/<uuid>` and the normal form `POST` Save at the same route for `text_json_diff` watches.

- **Rendered form:** Every initial and required subsequent editor render contains zero `input`, `textarea`, or `select` elements named `method`, `body`, `headers`, `webdriver_delay`, `webdriver_js_execute_code`, or `ignore_status_codes`. The retained tabs, Save action, URL editing, ignore-text editing, interval controls, and backend selector remain usable.
- **Backend selection:** The retained `fetch_backend` values include Basic (`html_requests`), WebDriver (`html_webdriver`), and System settings default (`system`). Each can be selected, saved with the ordinary visible `Updated watch.` confirmation, and reopened with that selection retained. The choice inventory need not be exclusive, and its initial selection is unconstrained.
- **Successful ordinary edits:** Valid literal URL/title changes, literal Ignore lines containing configuration, valid custom-minute intervals, and selection of global interval settings retain their normal save-and-reopen behavior and visible success confirmation.
- **Invalid custom interval:** With global settings disabled, an empty or all-zero interval produces visible interval-specific rejection containing `At least one time interval`, continues the edit flow, produces no success confirmation, and persists none of the rejected changes.

No new HTTP status, structured error response, forged-submission rejection, or non-editor payload policy is specified. Advanced stored-value behavior across editor saves, stored-override execution, global browser timing, script execution, and fetching-engine response processing are outside this task’s contract.
