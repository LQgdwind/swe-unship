## Task Description

Retire operator-based document mutation through Mongita’s `Collection.update_one` and `Collection.update_many`. Applications should use whole-document replacement through `replace_one` for document changes. Keep both retired names available as callable rejection boundaries: retrieving either attribute must succeed, and rejection must occur when the retrieved callable is invoked.

This is a focused capability removal, not a redesign of the embedded database. Replacement, querying, cursors, indexing, insertion, deletion, document isolation, and persistence remain supported. Preserve the existing public package and handle APIs outside the retired mutation capability.

## Requirement Changes

Calls to either update method using valid dictionary filters and formerly supported `$set`, `$inc`, or `$push` update dictionaries, with explicit `upsert=False`, must raise the public `errors.MongitaNotImplementedError` instead of returning a successful `UpdateResult`. This applies whether the filter matches one document, multiple documents, or no documents.

Rejection must leave the complete stored document set unchanged, including nonmatching documents, nested values, list contents, and absent fields or branches. This obligation applies to memory storage and disk storage; closing and reopening disk storage must not reveal a deferred change from a rejected operation. Valid operator calls with `upsert=True` remain unsupported and must likewise raise `MongitaNotImplementedError` without changing stored documents.

The retired attributes must not resolve through ordinary dynamically named subcollection fallback, even if ordinary collection objects happen to be callable. Dedicated callable boundaries are acceptable without restrictions on their runtime class or inheritance. Unrelated named-subcollection access remains supported.

No additional requirements are introduced for malformed update calls, omitted arguments, unsupported optional inputs, reflected signatures, annotations, validation precedence, or exact rejection messages. Existing applicable error boundaries remain, but successful operator mutation and its result production are no longer supported. Internal organization and removal of unused mutation machinery are implementation choices.

## Features to Preserve

Whole-document replacement must continue to preserve the stored identifier, replace rather than merge the remaining content, remove omitted fields, and leave unrelated documents unchanged. Preserve matched replacement when the replacement omits `_id` or supplies the same identifier. Acceptance of a conflicting replacement identifier is not required. This task adds neither a replacement-input copying guarantee nor a requirement to validate an identifier discarded from replacement input.

Preserve the following adjacent behavior:

- Queries retain equality, scalar membership in list-valued fields, comparison operators, `$in`, `$nin`, conjunctive filters, counting, and ordinary or dotted `distinct`. Dotted queries traverse dictionaries and integer list positions. Unresolved paths, including non-integer or out-of-range list addressing and descent into scalar elements, match nothing rather than raising. Whole-list and nested-mapping equality remain structural.
- Query validation remains mandatory. `$in` and `$nin` require list operands, with non-list operands raising `MongitaError` both with and without a user index. Non-dictionary filters, including falsy non-dictionary values, raise `MongitaError` through `find_one`, `find`, `distinct`, `count_documents`, and `replace_one`. `None` retains its existing no-filter meaning only where supported. Invalid query calls leave stored documents unchanged.
- Insertion preserves generated `bson.ObjectId` identifiers and supplied string identifiers verbatim. Invalid supplied identifiers, including invalid falsy values, raise `MongitaError` at insertion and direct identifier-query boundaries. An empty string is a valid identifier, not an absent identifier: single and bulk insertion results, querying, replacement, deletion, and replacement upsert must preserve that distinction.
- Bulk insertion retains `ordered=True` as its default. A duplicate or malformed document raises `MongitaError`; ordered insertion keeps the successful prefix and stops before later documents, while unordered insertion continues to valid later documents before reporting failure. Existing documents must not be overwritten by duplicates.
- Single and bulk insertion leave caller documents unchanged, including nested values and the absence of `_id` in identifier-free inputs. Later mutation of caller-owned nested data must not affect stored data. Query outputs are independent nested copies, including after replacement and when reading disk storage; mutating returned values must not alter immediate or reopened stored content.
- Public index creation, inspection, naming, dropping, and validation remain supported. Indexes must remain consistent with insertion, replacement, and deletion and must not change query answers. Disk reopening preserves complete documents, nested values, datetime values, equality and comparison query results, and subsequent replacement/deletion writes across further reopening. Persistence of optional user-index definitions is not required; scan-equivalent query correctness is sufficient.

Retain existing cursor sorting, pagination, navigation, single-pass exhaustion, cloning, closing, and error boundaries. Preserve isolated, ephemeral memory clients, client/database/collection metadata and options, public imports, lazy handle access, listings, naming validation, and documented unsupported-versus-unknown attribute behavior. Dropping a collection or database by name or by its public object handle must remove the requested data without disturbing unrelated data.

## API Contract

`Collection.update_one(filter, update, upsert=False)` and `Collection.update_many(filter, update, upsert=False)` remain callable using these arguments. The valid operator-update calls described above raise `errors.MongitaNotImplementedError`, produce no successful result, and leave stored documents unchanged.

`Collection.replace_one(filter, replacement, upsert=False)` continues to return `results.UpdateResult`:

- A matched replacement preserves `_id` and reports `matched_count == 1` and `modified_count == 1`, including an existing empty-string identifier and either upsert mode. No matched `upserted_id` value is prescribed here.
- No match without upsert reports zero matched and modified documents and inserts nothing.
- An unmatched ordinary-field upsert whose filter and replacement omit `_id` inserts the replacement, reports zero matched and one modified document, and returns a `bson.ObjectId` as `upserted_id`.
- An unmatched upsert with an explicit string `_id` filter, including an empty string, stores the replacement under that requested identifier while preserving existing documents. No additional result-count or `upserted_id` guarantee is imposed for this branch.

Retain existing insertion and deletion result types, query return types, required-argument errors outside the retired methods, and unspecified ordering of unsorted results. `find_one` returns a dictionary or `None`; `find` returns a cursor; `count_documents` requires a filter and returns an integer; `distinct` returns a list.

Preserve `PyMongoError` as the identical alias of `MongitaError`. `MongitaNotImplementedError` inherits from both `MongitaError` and `NotImplementedError`; `InvalidName`, `InvalidOperation`, `OperationFailure`, and `DuplicateKeyError` remain subclasses of `MongitaError`. No private storage representation, module layout, index metadata container, or particular rejection mechanism is prescribed.
