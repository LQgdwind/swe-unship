## Task Description
Complete the deferred customer-import phone-validation repair and retire legacy XML uploads from Bagisto’s Admin Data Transfer workflow. Preserve support for CSV, XLS, and XLSX, including the existing browser-CSV MIME repair.

Round one retained the importer-specific phone validation while repairing CSV upload admission, action and validation-strategy checks, and optional replacement uploads. This round must integrate the existing shared phone rule into customer-import row validation, alongside the XML retirement described below.

The XML change concerns the public admin upload workflow and its sample downloads. It does not require deleting stored XML files, sample assets, or unused XML reader classes, or disabling internal XML processing outside these boundaries. Retained upload acceptance is not a guarantee that every accepted file will subsequently validate or import business records successfully.

## Requirement Changes
Complete customer phone validation:

- In `Webkul\DataTransfer\Helpers\Importers\Customer\Importer::validateRow()`, replace the importer-specific phone regex with nullable validation using the existing `Webkul\Core\Rules\PhoneNumber` rule.
- Empty or null phone values remain optional. For nonempty values, use the shared rule’s optional leading plus followed by one or more digits, without an importer-specific length limit.
- Leave the shared rule itself and the customer source schema unchanged. Preserve unrelated customer-field validation, customer-group validation, existing duplicate checks, and the existing delete-action path.
- Invalid phone values must produce ordinary customer-row validation errors through the existing Validate workflow, not prevent an otherwise supported upload from being created.

Retire XML discovery and downloads:

- Both Create Import and Edit Import must render normally without XML format options or XML sample links. Their Download Sample menus must retain CSV, XLS, and XLSX for the selected configured importer.
- Previously known XML sample URLs must also be unavailable. An authenticated request to `/admin/settings/data-transfer/imports/download-sample/{type}/xml` for a configured importer must return HTTP 404 with a rendered error page rather than a sample download. Hiding the link alone is insufficient.

Retire XML upload admission:

- Submitting an XML file through Create Import must produce the ordinary visible validation error associated with the File field. This applies to XML presented as either `text/xml` or `application/xml`, including the Products and Customers workflows. Keep the administrator on the creation form, without creation success or navigation to a new import detail page. Do not create an import record.
- Submitting an XML replacement through Edit Import must likewise produce a visible File validation error without update success. Preserve the existing import, its uploaded-file identity, and its persisted options. Do not persist accompanying option changes, including Allowed Errors.
- For a pending import, rejected XML replacement must leave it pending with its original file and options.
- For an already validated import, rejection must preserve the prior validation outcome, including displayed processed-row, invalid-row, and error counts and error content. It must not clear that result or restore the pending Validate action.

Use normal file-validation responses for rejected uploads, not fatal pages or unavailable create/update routes. No particular translated validation-error wording is required.

## Features to Preserve
CSV, XLS, and XLSX must remain accepted for ordinary creation and replacement uploads when the other form fields are valid. Preserve browser CSV acceptance with `text/plain` and `text/csv`, as well as the existing `application/csv` allowance. Genuine XLS workbooks using `application/vnd.ms-excel` and XLSX workbooks using `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` must remain supported.

Successful creation must retain success feedback and redirect to the new import’s detail flow. Successful supported-format replacement must retain update-success feedback, change the uploaded-file identity, persist accompanying valid option changes, and leave the detail workflow pending with Validate available.

CSV, XLS, and XLSX sample links must continue to download successfully with filenames carrying the corresponding format extension. Preserve these links on both forms and their relationship to the selected importer.

Editing without a replacement file must remain supported. A valid Allowed Errors change must save successfully, persist after reopening Edit, and retain the existing uploaded-file identity. For an already validated import, an accepted edit must retain the existing reset behavior: return the import to pending, make Validate available again, and remove the previous validation panel. This accepted-update lifecycle is distinct from rejected XML submissions, which must leave the prior validation state untouched.

Preserve the existing action and validation-strategy checks, other customer-row validation, and customer delete-action behavior. The phone repair must not bypass unrelated validation or impose append-only phone checks on the delete path.

Keep the authenticated Admin Catalog Products listing workflow working, including its existing search and navigation behavior.

## API Contract
Keep the existing public controller signatures and admin routes:

- `ImportController::create()` serves the Create Import form at `/admin/settings/data-transfer/imports/create`.
- `ImportController::edit(int $id)` serves Edit Import at `/admin/settings/data-transfer/imports/edit/{id}`.
- `ImportController::store()` handles `POST /admin/settings/data-transfer/imports/create`.
- `ImportController::update(int $id)` handles `PUT /admin/settings/data-transfer/imports/update/{id}`.
- `ImportController::downloadSample(string $type, string $format)` handles `/admin/settings/data-transfer/imports/download-sample/{type}/{format}`.

For valid configured importers, both forms must expose the retained sample formats, retained sample requests must download successfully, and XML sample requests must return the explicit 404 outcome. Unknown importers and other malformed sample requests are outside the changed contract.

Create and update must continue using the existing authenticated form workflow. Retained uploads follow the normal success and persistence behavior; rejected XML uploads follow the visible File validation-error and state-preservation behavior above. No new endpoint, response schema, exact translated message, or generated filename is required.

Customer append-row validation must delegate nullable phone validation to the unchanged shared `PhoneNumber` rule through the existing upload-and-Validate workflow. Use otherwise valid customer rows with the existing required fields and a valid customer group when checking phone behavior. Keep the source schema and non-phone validation unchanged.
