## Task Description

Simplify `dns.zone.from_text` by retiring master-file convenience syntax while preserving explicit DNS record imports and populated `Zone` workflows. The importer must remain a usable public producer of zones, and default zone serialization must remain suitable for re-import. This is a narrow syntax retirement, not removal of zone parsing or a redesign of the DNS protocol library.

Keep the library usable offline with only the Python standard library and retain its existing installable `dnspython` package exposing `dns`.

## Requirement Changes

For `dns.zone.from_text(text, origin=...)`, reject these master-file constructs with built-in `NotImplementedError`:

- `$ORIGIN` directives.
- `$TTL` directives.
- The `@` owner shorthand.
- Owner-omitting continuation records introduced by leading whitespace.
- Parenthesized logical records.
- Semicolon comments outside quoted or escaped record data.

Do not silently discard or reinterpret these constructs. Rejection must not return a partially populated zone; no particular exception message is required.

Continue accepting newline-separated explicit records. Each record starts with its owner at the beginning of its line and explicitly supplies its numeric TTL, class, and type. An explicitly supplied absolute origin provides the zone context. Owners and name-bearing record data may be absolute or relative to that origin. Empty lines remain allowed.

Distinguish retired syntax from quoted and escaped data. Preserve ASCII TXT punctuation, escaped quotes, literal backslashes, and escaped special characters as data. A backslash-escaped physical LF inside a quoted TXT token remains an LF byte within that token and the same explicit logical record. Quoting continues across that physical-line boundary, so subsequent whitespace and punctuation within the quote must not become an omitted owner, comment, or parenthesized record. Syntax following a genuinely closed quote remains syntax. This exception does not restore owner inheritance or parenthesized multiline records.

These removals apply to the zone importer only. They do not independently remove syntax or operations from other public entry points, including `dns.name.from_text("@", None)`.

## Features to Preserve

Preserve zone origin, relative node keys, lookup through `zone[name]` and `find_node`, node rdataset access, iteration, cardinality, serialization, and populated-zone equality. Iteration yields relative `dns.name.Name` objects; the apex key is the empty relative name, with no labels, and still renders as `@`. Missing-node lookup through `find_node` raises `KeyError`. Equal populated zones remain equal after independent import; same-origin zones with different record contents must remain distinguishable.

Explicit imports and default serialization/re-import must preserve A, AAAA, NS, CNAME, PTR, MX, SOA, TXT, and SRV values, class/type, dataset and record cardinalities, and TTLs. Preserve all SOA names and numeric fields, MX preference and qualified exchange, SRV priority/weight/port and target, and TXT ordered byte tuples. Name-bearing values may be represented relatively or absolutely provided qualification with the supplied origin preserves their meaning. IPv6 presentation may use any valid equivalent spelling.

Basic imports do not require both apex SOA and NS datasets: populated address-record zones remain supported with neither, or with only one of those apex datasets. Compatible A and TXT records aggregate separately by owner/class/type, minimizing TTL independently within each dataset. Preserve nested owners and the order of strings within each TXT record through serialization.

Retain the existing semantic boundaries of the surrounding public APIs:

- `dns.name`: labels, root and empty names, relativity, escaping/reparsing, case-insensitive equality/hash, hierarchy, parent, concatenation, indexing, canonical right-to-left ordering, and wire conversion. Ordinary wire output preserves label case; canonicalized output lowercases it.
- `dns.rdata`: supported record fields, immutability, value comparison and canonical ordering, text/wire conversion, generic unknown-type presentation and reparsing, and TXT per-string wire-length prefixes. MX presentation separates preference and exchange with one space; TXT presentation uses double-quoted tokens separated by spaces.
- `dns.rdataset` and `dns.rrset`: constructors, factories, compatible insertion, TTL minimization, ownership, contents, indexing, slicing consistent with iteration, cardinality, and ordinary text/wire rendering. Incompatible type or class insertion raises `dns.rdataset.IncompatibleTypes`; no record-hashing requirement is introduced.
- `dns.message`: construction, IDs, headers, question and data sections, record coalescing, distinct owner/type RRsets, section order, valid compression, EDNS/payload, and ordinary and extended response codes. Queries default to RD, class IN, and no EDNS (`edns == -1`); response skeletons set QR and copy ID and question. Non-EDNS responses must not gain a spurious OPT record.
- `dns.renderer.Renderer`: question, RRset, rdataset, section, header, and EDNS operations. Repeated-name compression must use valid backward references, including across sections, without prescribing a compression destination. Oversize additions through `add_question`, `add_rrset`, and `add_rdataset` raise `dns.exception.TooBig` immediately, roll back the rejected wire addition, and leave the renderer usable for fitting additions without stale compression references.

Preserve enum conversions and protocol values, malformed-message errors, serial arithmetic with unsigned wraparound, TSIG key/algorithm normalization and authentication, keyring conversion, UPDATE construction and wire conversion, NameDict lookup/deepest-ancestor semantics, reverse-name conversion, and IPv4/IPv6 conversion interfaces.

## API Contract

Keep `dns.zone.from_text` importable and callable. Supported explicit-record text with an explicit absolute origin returns a populated `Zone`; retired syntax raises built-in `NotImplementedError`. No new reflection signature or internal layout is required.

Default `Zone.to_text()` must emit supported explicit records, including an explicit apex owner rather than retired shorthand. Callers may decode a bytes result before passing text to `from_text`. Re-import with the same origin preserves populated-zone equality, record values, and TTLs. Old default owner presentation need not remain unchanged; no particular record order or incidental spacing is required. This does not add obligations for source-only serialization options or optional origin-validation APIs, nor a raw non-ASCII TXT encoding policy.

Preserve the inclusive 255-octet DNS name wire limit for absolute names and relative names expanded with an absolute origin, in both bytes-returning and public file-writing output. Oversized construction or expansion raises `dns.name.NameTooLong`, derived from `dns.exception.FormError`; labels exceeding 63 octets remain rejected. This task imposes no missing-origin or relative-origin serialization error policy.

`Rdata.to_wire()` without a file returns bytes; `dns.rdata.from_wire(rdclass, rdtype, wire, current, rdlen)` retains designated-range parsing, including A and NS data embedded within a larger buffer. Short malformed DNS messages raise `FormError`, and unknown type mnemonics raise `UnknownRdatatype`.

TSIG-signed parsing succeeds with the correct named key and raises `dns.exception.DNSException` for an omitted or `None` keyring, an unknown named key, or a wrong secret. Successful verified parsing reports `had_tsig == True`; unsigned parsing requires no keyring and reports `False`. Address-to-binary conversions return bytes, while binary-to-address and reverse-name-to-address conversions return strings preserving address value, without requiring one IPv6 spelling.
