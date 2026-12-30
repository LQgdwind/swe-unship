## Task Description

Move bug reporting to an upload-and-receipt workflow: retire local diagnostic TAR downloads and let users copy a submitted report’s link from the successful-upload confirmation. This avoids unmanaged local diagnostic archives while making uploaded reports easier to reference.

The relevant production interfaces are in `src/rageshake/submit-rageshake.ts` and `src/components/views/dialogs/BugReportDialog.tsx`, with localized English presentation in `src/i18n/strings/en_EN.json`. Limit the change to local bug-report export and upload receipts. Report collection, upload transport, submission lifecycle, and existing upload-error explanations remain supported.

## Requirement Changes

Remove the dialog’s Download logs action and its download-specific state, handlers, callbacks, and progress display. Opening the dialog, editing its upload form, and submitting a report must not invoke `downloadBugReport`. There is no replacement local-download workflow or download-error presentation.

Keep `downloadBugReport` exported for import compatibility, but retire its functionality. Every invocation must return a rejected promise containing an `Error` with the exact message “Local bug report downloads are no longer supported.” This applies with omitted options and with log collection requested. Rejection must occur before collecting report information, retrieving report logs, invoking a supplied progress callback, or creating or activating browser-download DOM elements.

This retirement does not remove `collectBugReport`, change its `gzipLogs` parameter, disable uploads, or affect unrelated media downloads, room exports, or key exports.

Preserve the existing upload-form behavior:

- Reject submission when both notes and issue URL are empty or whitespace-only, displaying the existing validation feedback without uploading. Either field may provide the required context.
- Disable Send logs while an upload is pending so repeated activation cannot submit another report. Continue presenting upload progress.
- On upload failure, clear the upload busy state and progress, retain the draft notes, issue URL, and dialog label, and allow an explicit retry with the same submission options.
- Successful submission still calls `onFinished(false)` once and opens the Logs sent confirmation containing Thank you!, without a cancel button. Receipt controls supplement this confirmation and must remain usable after the original report dialog closes.

Keep the existing error-specific advice: `DISALLOWED_APP` explains application incompatibility; `REJECTED_BAD_VERSION` explains an outdated version; `REJECTED_UNEXPECTED_RECOVERY_KEY` explains the safety rejection; other codes beginning with `REJECTED` explain a policy rejection; other structured errors use the server-unknown explanation. Non-`RageshakeError` failures retain the ordinary upload-failure fallback. A truthy `policyURL` renders Learn more with that URL as its href and `target="_blank"`; without a supplied policy URL, no such link appears.

## New Requirements

After a successful upload, expose an accessible, localized Copy report link action inside the existing success confirmation. The receipt belongs to that completed upload and uses exactly the returned report URL, without modifying its contents.

Copying must be explicitly user initiated. Merely submitting the report or opening its confirmation must not write to the clipboard. Activating Copy report link calls `navigator.clipboard.writeText` with the upload’s returned URL.

Use the application’s localization system for the action and its feedback. The English strings are “Copy report link”, “Report link copied.”, and “Failed to copy report link.” Translated presentation must apply to the action, success status, and failure feedback rather than leaving hard-coded English text visible.

Do not announce successful copying before the clipboard promise resolves. After resolution, announce “Report link copied.” through an accessible status message in the confirmation. While a copy operation is pending, no success announcement for that attempt may appear.

If the clipboard promise rejects, display “Failed to copy report link.”, do not announce success for the failed attempt, and leave the copy action enabled and available for another explicit attempt. Retrying must copy the same receipt URL; a successful retry announces completion only after its own clipboard promise resolves. Copy attempts, clipboard failures, and successful copying must never submit another report.

## API Contract

Retain `downloadBugReport(opts?: IOpts): Promise<void>` in `src/rageshake/submit-rageshake.ts` with its existing callable options boundary and the unconditional rejection described above.

Retain the default export `sendBugReport(bugReportEndpoint?: string, opts?: IOpts): Promise<string>`, with options defaulting to an empty object. It collects the report as `FormData`, POSTs that body to the supplied endpoint, and resolves to the response’s `report_url`. A missing endpoint rejects with `Error("No bug report endpoint has been set.")` before fetching. When `AbortSignal.timeout` is available, fetch receives its five-minute timeout signal. Abort and ordinary network rejections propagate unchanged rather than becoming successful results.

Preserve the existing response-format boundary: the Content-Type value must equal `application/json` exactly. Do not broaden recognition to parameterized JSON content types. Unexpected content types are not JSON-decoded and produce a `RageshakeError` with `errorcode="UNKNOWN"`, `error="Rageshake server responded with unexpected type"`, the response status, and no policy URL. JSON HTTP failures with `errcode` retain the server’s diagnostic data; failures without `errcode` use that same UNKNOWN fallback. Keep the existing status boundary: statuses below 200 or at least 400 are failures.

Keep `RageshakeError(errorcode: string, error: string, statusCode: number, policyURL?: string)` exported, extending `Error` and retaining its readonly diagnostic properties and existing constructor compatibility.

Retain `collectBugReport(opts?: IOpts, gzipLogs?: boolean): Promise<FormData>`, with empty options and `gzipLogs=true` by default. Preserve existing metadata, custom fields, labels, and collection progress semantics. Requested logs remain UTF-8 encoded and gzip-compressed by default; explicit `gzipLogs=false` preserves their original UTF-8 bytes. Log entries retain the existing `compressed-log` form-field representation. With `sendLogs=false`, report logs are not retrieved and no log payload is added.

Keep `BugReportDialogProps` compatible. Submission continues using the configured endpoint, `sendLogs:true`, its upload progress callback, and the optional dialog label in `labels`. Preserve the existing notes-and-issue text composition: nonempty notes followed by two newlines, then `Issue: ` and the entered issue URL, or `No issue link given` when absent. Existing collection helpers, feedback submission, and other unrelated application APIs retain their current semantic boundaries.
