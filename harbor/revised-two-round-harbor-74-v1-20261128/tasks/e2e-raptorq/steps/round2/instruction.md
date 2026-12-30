## Task Description

Restore the original metadata-only default-configuration API while adopting a single-source-block transport profile for the Rust `raptorq` library. Retire construction of encoders and decoders that coordinate multiple source blocks within one object. Callers needing larger transfers must divide them into separate objects outside the library.

This is a capability removal at the default-feature crate-root APIs `Encoder::new` and `Decoder::new`, not a redesign of RaptorQ encoding, symbol numbering, or algebraic recovery. Keep the existing public entry points and signatures available. Preserve single-block packet production and recovery, including repair-only recovery and sub-block interleaving.

## Requirement Changes

Restore `ObjectTransmissionInformation::with_defaults(transfer_length, max_packet_size)`, deferred from round one. This metadata-only API derives `T`, `Z`, `N`, and `Al` by RFC 6330 §4.3 using `WS = 10 * 1024 * 1024` bytes, with default alignment `8` when the maximum packet size is at least `64`, otherwise `1`. Preserve the supplied transfer length. The derived symbol size must not exceed the maximum packet size and must be a multiple of the alignment; the source-block count must be positive. Choose the minimum sub-block count `N` satisfying the RFC §4.3 parameter-derivation condition for the derived source-block count and memory budget.

Default metadata derivation must not require allocation of an input object or a buffer proportional to its transfer length. It must continue to return valid multi-block metadata when the RFC derivation requires it. For single-block results, the returned configuration must be usable for source-packet and repair-packet recovery. Keep `Encoder::with_defaults` working independently of the previously deferred endpoint; its shared internal parameter derivation remains supported.

For an otherwise valid `ObjectTransmissionInformation` whose `source_blocks()` is greater than one:

- `Encoder::new(data, config)` must panic during construction. This applies even when the input length exactly matches `config.transfer_length()` and all other parameters are valid.
- `Decoder::new(config)` must panic during construction instead of returning a multi-block receiver. Rejection must not be deferred until packet ingestion.
- The restriction covers any source-block count greater than one, not just two blocks. It applies independently of object padding, balanced or uneven block sizing, and sub-block interleaving.
- Decoder rejection applies equally to directly constructed metadata and metadata restored through serialization and deserialization.

No particular panic message is required, and no custom error type or `Result` return is introduced. Removing either constructor or changing its signature is not an acceptable substitute for runtime rejection.

Keep metadata representation separate from transport-profile enforcement. `ObjectTransmissionInformation::new`, `ObjectTransmissionInformation::deserialize`, and the restored metadata-only `with_defaults` API must continue to support otherwise valid multi-block metadata. Such metadata must remain inspectable and serializable without constructing an encoder or decoder.

Do not add new behavior for other invalid inputs. This change introduces no additional requirements for source-block convenience APIs, optional features, internal module organization, or solver implementation.

## Features to Preserve

Preserve the existing wire APIs for `PayloadId`, `EncodingPacket`, and `ObjectTransmissionInformation`, including their existing equality, copying or cloning, field accessors, and round-trip serialization. Multi-block metadata must retain its supplied transfer length, symbol size, source-block count, sub-block count, and alignment.

Retain the public RFC partition function and extended-source-symbol lookup. `partition` must continue to return the long and short partition sizes and their respective counts. `extended_source_block_symbols` must continue to select the smallest applicable RFC systematic-table value at least as large as its input, with non-shrinking and fixed-point behavior in its existing supported domain. These utilities must not become mechanisms for rejecting multi-block objects.

For supported single-block objects, preserve:

- Systematic source payloads and source-symbol identities. Source packets identify block zero and use ESIs from zero through `K - 1`. Without sub-block interleaving, concatenating source payloads in ESI order reproduces the padded object.
- Packet counts and ordering: requesting `r` repairs produces `K` source packets followed by `r` repair packets. Preserve existing repair identifiers and allocation; this task must not revise numbering for extended-symbol cases.
- Source-only recovery and `None` results while input is insufficient. Successful recovery returns the original bytes, with length exactly `transfer_length()` and encoder padding removed.
- Recovery of a single-symbol object, an object smaller than a symbol, an object whose length is not a symbol-size multiple, and larger single-block objects.
- Recovery under supported packet-loss conditions, including mixed source-and-repair input, repair-only input, and repair-only recovery with small overhead. Do not disable repair generation or algebraic recovery to implement the new profile.
- Existing default-configuration behavior and successful single-block default-based round trips. Sub-block interleaving within one source block remains supported and must recover the original byte order.

These preservation requirements retain the existing supported behavior; they do not introduce universal recovery-probability, performance, allocation, malformed-packet, or optional-feature guarantees. The metadata-only allocation boundary specified above remains required.

## API Contract

Keep these crate-root interfaces available with their existing signatures:

- `Encoder::new(data: &[u8], config: ObjectTransmissionInformation) -> Encoder`
- `Encoder::with_defaults(data: &[u8], maximum_transmission_unit: u16) -> Encoder`
- `Encoder::get_config(&self) -> ObjectTransmissionInformation`
- `Encoder::get_encoded_packets(&self, repair_packets_per_block: u32) -> Vec<EncodingPacket>`
- `Decoder::new(config: ObjectTransmissionInformation) -> Decoder`
- `Decoder::decode(&mut self, packet: EncodingPacket) -> Option<Vec<u8>>`

`Encoder::with_defaults` retains its existing default-selection boundary and relationship to `Encoder::new`; do not introduce a new large-object policy. `get_config` returns the configuration used by the encoder. `decode` consumes one packet and returns `None` when more input is needed or `Some(Vec<u8>)` when the supported single-block object has been recovered.

Implement `ObjectTransmissionInformation::with_defaults(transfer_length: u64, max_packet_size: u16) -> ObjectTransmissionInformation` with the restored metadata-only behavior described above.

Retain `ObjectTransmissionInformation::new(transfer_length: u64, symbol_size: u16, source_blocks: u8, sub_blocks: u16, alignment: u8) -> ObjectTransmissionInformation`, its five existing accessors, `serialize(&self) -> [u8; 12]`, and `deserialize(data: &[u8; 12]) -> ObjectTransmissionInformation`. Its wire layout remains: bytes 0–4 hold the big-endian transfer length; byte 5 is reserved and serialized as zero; bytes 6–7 hold the big-endian symbol size; byte 8 holds the source-block count; bytes 9–10 hold the big-endian sub-block count; and byte 11 holds alignment.

`PayloadId` retains its four-byte representation: one source-block-number byte followed by a 24-bit big-endian ESI. `EncodingPacket` retains that serialized identifier followed verbatim by payload bytes, with its existing construction, access, serialization, deserialization, and consuming `split` APIs. No new malformed-wire behavior is specified.
