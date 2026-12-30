## Task Description

Retire selected bitvector overloads from pySMT’s human-readable (HR) input language. At the parsing boundary, the selected punctuation must retain its Boolean or arithmetic meanings but deliberately reject its retired bitvector interpretations. Clients exchanging these bitvector expressions should use SMT-LIB instead.

This is a parser-language change, not removal of bitvector support. Keep HR parsing useful for supported formulas, preserve public bitvector construction and computation, and retain diagnostic HR rendering even when that rendering can no longer be parsed back.

## Requirement Changes

At `pysmt.parsing.HRParser(env=...).parse(string)`, raise the existing `pysmt.exceptions.PysmtSyntaxError` for:

- Binary `+`, `-`, and `*` when the left operand is bitvector-typed.
- Binary `&` and `|` when the left operand is bitvector-typed.
- Unary `-` applied to a bitvector operand.

Retirement is type-based, not restricted to bare identifiers. It applies to bitvector constants, supported compound operands, and retired operations nested inside larger expressions. For the binary forms, rejection is selected by the left operand’s bitvector type and must not depend on the right operand having a compatible width or type.

These interpretations must return no formula. Reject them deliberately during parsing without constructing the retired bitvector operation first, whether through a formula manager or direct node construction. Do not attempt an arithmetic or Boolean interpretation and rely on its downstream type error, including catching that error and translating it into a syntax error. Construction of supported operands and surrounding nonretired operations remains allowed, as do unrelated initialization and independent public bitvector construction.

After rejection, the same parser must remain usable for declared identifiers and retained quantified HR formulas. No particular diagnostic wording is required.

Limit the change to these interpretations. Do not disable HR parsing, remove punctuation needed by non-bitvector formulas, change public FormulaManager constructor semantics, or change SMT-LIB parsing. Other HR operators remain outside the retirement scope. This task adds no unary `~` spelling requirement and imposes no compatibility requirement on internal lexer helper names.

## Features to Preserve

Preserve integer addition, subtraction, multiplication, and unary negation, together with Boolean conjunction and disjunction. Unary integer negation must retain the construction `Times(Int(-1), operand)`, with the constant preceding the operand. Preserve Boolean/arithmetic HR round-tripping, conditional expressions using `?` and `:`, and formulas containing shared subexpressions.

Preserve quantified HR parsing and serialization, including universal quantification over declared integer symbols whose body is an implication of arithmetic comparisons. Full serialization followed by parsing in the same environment must reconstruct these formulas without simplification. Retain the lowercase `forall` rendering convention, including when a parser is reused after a rejected bitvector expression.

Keep diagnostic HR printing of publicly constructed `BVAdd`, `BVSub`, `BVMul`, `BVAnd`, `BVOr`, and `BVNeg` formulas using their respective punctuation. Incidental whitespace and parenthesis layout are not contractual.

Preserve bitvector construction, typing, fixed-width computation, overflow wrapping, and standard constant folding. Retain HR reconstruction from full serialization for the adjacent supported bitvector families: bitwise negation and XOR; logical and arithmetic shifts; signed and unsigned comparisons and `BVComp`; extraction and concatenation; signed and unsigned division and remainder; rotations; zero and sign extensions; and conversion to natural numbers. Preserve signed-modulus computation as well. This does not require adding new HR spellings for these operations.

Preserve the existing semantic boundaries of substitution, hash-consed DAG sharing, Boolean simplification, NNF conversion, prenex normalization, analysis oracles, walkers, fresh symbols, cross-environment normalization, and string/array workflows. In particular:

- Substitution must continue through nested quantifiers while respecting bound-variable scope and preserving shared reconstructed nodes.
- NNF retains negation propagation and quantifier duality. Prenex normalization hoists quantifiers and avoids capturing free symbols through alpha-renaming; neither fresh names nor conjunction operand order is canonical.
- Free-variable, atom, size, and theory analysis remain intact. Quantifier analysis distinguishes quantifier-free formulas from quantified formulas even beneath a connective.
- Walker grouped dispatch, fallback, child-result ordering, DAG memoization, identity reconstruction, generator-based tree traversal, inheritance, and parent-handler delegation remain supported.

## API Contract

`HRParser(env=None)` remains callable and returns a parser exposing `parse(string)`. Successful parsing returns a formula node. Omitted or `None` environments select the current environment. An explicitly supplied environment supplies identifier declarations, types, and formula construction without changing the current global environment or falling back to declarations available only there. An undeclared ordinary identifier raises `UndefinedSymbolError`.

`serialize(formula, threshold=None)` retains its string-return contract; `threshold=None` provides full HR rendering. This change introduces no bytes-input guarantee for `HRParser.parse`. Public constructors retain eager type validation and their existing `PysmtTypeError` boundaries, distinct from the new HR syntax rejection.

SMT-LIB remains an executable interchange path for the retired HR interpretations, including symbolic bitvector operations compared with same-width constants. Preserve script production, serialization, parsing, and strict formula extraction, along with Boolean, arithmetic, bitvector, quantified, and let-binding workflows. `SmtLibScript.serialize(outstream, daggify=True)` retains DAG serialization by default and tree serialization with `daggify=False`. Explicitly assembled scripts must preserve their complete ordered command and argument sequence, including the position of `check-sat`, whether terminal or followed by further commands. Multiple assertions retain conjunction extraction, and serialization/parsing preserves both strict and last-formula results within their existing boundaries. No fixed textual layout or let-binding arrangement is required.

`CNFizer.convert(formula)` retains its `frozenset` of `frozenset` clauses contract, and `convert_as_formula(formula)` returns the corresponding conjunction of disjunctions. Preserve Tseitin auxiliary variables and projected equisatisfiability: for each assignment to the original variables, the original formula holds exactly when some auxiliary assignment satisfies the CNF, including for implication and equivalence formulas. Retain valid CNF shape and polynomial structural Boolean output size in the input DAG, measured as clauses and literal occurrences over original atoms and auxiliary variables. The encoding is noncanonical: no fixed numerical cutoff, auxiliary names, or canonical encoding is required. This adds no universal polynomial runtime, theory numeric-payload byte-size, or expanded tree-serialization guarantee.
