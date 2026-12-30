## Task Description

Retire legacy x87 stack-machine instruction decoding from the rxdisasm command-line interface. The tool remains an x86-64 long-mode disassembler for its existing supported integer, system, MMX, SSE, VEX, and EVEX forms, but the legacy x87 opcode family is no longer supported.

This round combines x87 capability retirement with the EVEX displacement-compression requirement deferred from round one. It is not an x87 formatting correction or a general decoder cleanup. Limit changes to that retirement, the deferred functionality, and their shared decoding boundaries. The project must continue to build offline and produce `/app/rxdisasm`; no dependency-policy rewrite is requested.

## Requirement Changes

Implement the deferred EVEX displacement compression: when ModRM encodes a signed 8-bit displacement, print that displacement multiplied by the SDM tuple scale. Full-vector memory uses the vector byte width for xmm, ymm, or zmm. Broadcast memory uses its element size. Scalar and sub-vector tuples use their defined element or sub-vector size. Select the scale from the instruction's tuple definition, preserving the displacement's sign. Apply this to both source and destination memory operands and to ordinary and SIB addressing. Do not scale disp32 or non-EVEX encodings. Round one's ordinary signed disp8 decoding is the starting behavior, not an alternative final result.

Retire the first instruction's legacy x87 opcode family `0xD8` through `0xDF`, covering register, memory, arithmetic, comparison, constant, integer load/store, status, control, and environment forms. These forms must no longer return successful x87 disassembly; they must produce one error line beginning with `ERR: `.

Apply that retirement at the decoded opcode boundary after applicable legacy and REX prefixes. Operand-size and address-size prefixes, segment overrides, and applicable combinations of legacy and REX prefixes must not hide a retired opcode. Prefix handling and legality outside this family remain unchanged.

The retirement is not a raw-byte blacklist. A byte in the `D8`–`DF` range that is an immediate, displacement, ModRM/SIB component, or ignored trailing byte of a supported first instruction does not make that instruction retired. Decode only the first instruction on each input line. Rejection may occur before parsing retired operands; no particular helper, internal dispatch path, or Rust library API is required or forbidden.

Retirement is a recoverable per-line result. In a mixed input stream, each retired first instruction produces one `ERR: ` line, supported lines still produce their normal disassembly, and processing continues in input order. The process exits with status 0.

## Features to Preserve

Preserve the original task's remaining supported instruction families, legality rules, and byte-exact rendering conventions. In particular:

- Keep neighboring MMX decoding, including `pshufw`, and mandatory-prefix SSE shuffle forms distinct from x87.
- Keep VEX and EVEX decoding, extended registers, memory operands, and existing decorator placement. Restoring compressed displacement scaling must not change register-only forms, zero-displacement forms, disp32 forms, memory sizes, opmasks, zeroing, broadcast suffixes, or rounding/SAE order.
- Keep the original GPR aliases, effective-address formatting, immediate and displacement conventions, mnemonic aliases, and special rendering conventions outside retired x87 forms.
- Continue to reject undefined opcodes, reserved or unsupported encodings, invalid EVEX/VEX field combinations, illegal lock uses, and incomplete encodings through the existing error-line protocol. Adding EVEX scaling does not legalize an otherwise illegal encoding.
- Keep whitespace-tolerant hex input, blank-line handling, one result per nonblank line, first-instruction-only decoding, and ignored trailing bytes. Neither feature change may interfere with a supported instruction merely because its operands or trailing bytes contain a retired opcode byte.

No broader capability retirement, new removal boundary, or incidental behavioral guarantee is requested. Only successful decoding of the specified x87 family is removed; the deferred EVEX functionality is added back without redesigning unaffected code.

## API Contract

Build a standalone executable at `/app/rxdisasm`. It reads UTF-8 text from standard input until EOF. Each nonblank line represents hexadecimal bytes for one instruction; spaces and tabs may appear between bytes, and blank or whitespace-only lines are ignored. Decode the first instruction and ignore bytes after it.

For each nonblank line, write exactly one newline-terminated result to standard output, in the same order as the input. A supported instruction produces its existing byte-exact Intel-style disassembly. A retired x87 first instruction produces a line beginning with the literal `ERR: `; the text after that prefix is not prescribed. Unsupported or invalid input continues to use the existing error protocol. Do not emit successful x87 assembly for a retired instruction or terminate processing because a line is retired. Exit with status 0 after processing the stream.

Preserve lowercase mnemonics and registers, one space between a mnemonic and its first operand, comma-space operand separators, lowercase `0x` hexadecimal constants, and existing bracketed effective-address and memory-size formatting. EVEX compressed disp8 output uses the tuple-scaled signed value; other displacement rules are unchanged. Destination decorators retain their established order: opmask before zeroing or rounding/SAE. Broadcast suffixes remain immediately after the source memory address.

The command-line executable and its observable behavior are the contract. No new Rust library interface or internal implementation structure is required.
