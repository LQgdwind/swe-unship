## Task Description
Update CharLS with two independent changes: implement the encoder rewind/reuse functionality deferred from the first round, and retire execution of application-provided decoder metadata callbacks.

The starting implementation provides the JPEG-LS codec, its C API and C++ wrappers, metadata writing and parsing, and the original decoder callbacks. Encoder rewind/reuse was deliberately left unimplemented in the first round and must now become functional. Separately, applications must be able to decode streams containing COM and APPn metadata without allowing those segments to trigger application callbacks.

Keep this change focused. Callback retirement changes metadata notification, not image compression, metadata writing, marker recognition, or support for the special formats carried in APP8 segments. Preserve the remaining original library requirements and public interfaces.

## Requirement Changes
Implement encoder rewind through `charls_jpegls_encoder_rewind` and the corresponding `charls::jpegls_encoder::rewind()` wrapper. Rewind resets the write position to the beginning of the existing destination buffer, allowing another encode with the same encoder and output allocation.

After a successful encode followed by rewind:

- The reported bytes-written count is zero.
- The destination pointer and capacity remain configured; callers need not bind the destination again.
- Frame information, interleave mode, near-lossless setting, preset coding parameters, color transformation, and encoding options remain configured.
- A subsequent encode starts at the beginning of the destination rather than appending to the previous codestream. Its reported byte count describes the new output, which must decode correctly for the new input and retained settings.

Reuse must preserve the actual behavior of these settings, not merely permit a second API call. Lossless encoding remains exact, near-lossless encoding respects its configured error bound, preset parameters remain effective, and configured HP transforms and option-controlled metadata emission continue to work after rewind. This change imposes no new branding or exact textual serialization for version comments.

Retire decoder COM and APPn callback execution through the existing registration APIs:

- On a valid decoder with its source configured, before header reading, `charls_jpegls_decoder_at_comment` and `charls_jpegls_decoder_at_application_data` must return `invalid_operation` for a non-null handler.
- The C++ `at_comment` and `at_application_data` methods must reject nonempty function objects by throwing `charls::jpegls_error` carrying the corresponding `invalid_operation` error code.
- Rejection must not invoke the supplied handler or make it active for subsequent parsing. After the caller handles the rejection, the same decoder must still support successful header reading and decoding of a valid image.
- Null C handlers remain successful no-ops, including when an opaque, non-null user-context pointer is supplied. Empty C++ function objects likewise remain successful no-ops.

The retired capability includes callback-based payload and context delivery, APPn identity notifications, encounter-order notifications, replacement of an active handler, and callback-requested decoding aborts. Do not dispatch either metadata channel during header reading or later decoding, including COM segments encountered between scans in a planar image. Keep the existing compatibility entry points rather than deleting the public API.

## Features to Preserve
COM and ordinary APPn segments must remain writable and acceptable in encoded images without callback registration. Preserve their marker IDs, segment lengths, binary payloads—including embedded zero bytes—and successful image decoding. Metadata retirement must not make otherwise valid streams fail merely because they contain these segments.

Preserve the original encoder validation boundaries: COM and application-data payloads are limited to 65533 bytes, and application-data IDs must be in the range 0 through 15. Keep the existing error behavior for invalid arguments and oversized segments.

APP8 remains available for its existing special purposes. Preserve SPIFF header writing, reading and validation, directory entries, and end-of-directory handling. Preserve HP color-transform signaling and decoding; retiring application-data notifications must not bypass or disable recognition of these formats. SPIFF entry-size limits and the original validation rules remain unchanged.

Keep the rest of the original codec behavior intact: lossless and near-lossless operation, supported sample depths and component layouts, planar/line/sample interleave modes, preset coding parameters, reversible color transforms, wire-format rules, byte stuffing, buffer-size checks, and documented error handling. The change must not introduce unrelated format support or relax existing restrictions.

Successful null or empty callback registration, and rejected nonempty registration, must leave valid streams decodable. In lossless cases, decoded samples must still match the source exactly. Encoder metadata writing and decoder metadata acceptance must not depend on installing a handler.

## API Contract
Retain the public C symbols, callback typedefs, header declarations, and documented C++ wrapper signatures. In particular, preserve `charls_jpegls_decoder_at_comment`, `charls_jpegls_decoder_at_application_data`, `charls_jpegls_encoder_rewind`, and their wrapper methods. Preserve the existing callback parameter types, including payload size, APPn ID where applicable, and user context, even though nonempty registrations are now rejected.

Use the existing `charls_jpegls_errc` values and C++ error-category translation. C entry points remain `noexcept` and return errors; throwing C++ wrappers translate unsuccessful results to `charls::jpegls_error`. Keep the existing invalid-decoder and invalid-pointer behavior. The specified retirement result applies to the valid, source-configured, pre-header state; it does not establish new validation precedence for unrelated invalid states or lifecycle guarantees at other stages. Do not remove public error constants merely because metadata callbacks can no longer produce them during decoding.

Maintain the original installed-consumer build contract. The root `setup.sh` must build and install `libcharls.so` under `/usr/local/lib`, install the public headers under `/usr/local/include/charls`, and refresh the dynamic-linker cache. Existing C and C++ consumers must continue to compile against the installed headers and link with `-lcharls` without repository-specific include or library search paths. Preserve existing ownership and buffer-lifetime rules: rewind reuses the caller-owned destination rather than releasing or replacing it.
