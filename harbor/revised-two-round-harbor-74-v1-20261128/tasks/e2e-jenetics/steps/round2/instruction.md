## Task Description

Update the existing Java evolutionary-computation library in two independent ways: implement the numeric codec inverse encoders deferred from round one, and retire the numerical-reporting surface of `io.evolab.stat.DoubleMomentStatistics` while retaining observation counting.

Round one intentionally omitted value-to-genotype encoding for the common numeric scalar and fixed-length vector codecs. Their factories, genotype generation, decoding, and shared `InvertibleCodec` interface remain available. Round two must supply the omitted encoding functionality, not merely retain placeholders or change tests.

The statistics change is a narrowly scoped capability retirement, not a repair to statistical formulas, numerical precision, or rounding. Keep the affected reporting methods callable so existing callers can compile and link, but reject their use at runtime on populated double accumulators.

## Requirement Changes

Implement value-to-genotype encoding for the codecs returned by all six of these `io.evolab.engine.Codecs` factory overloads:

- `ofScalar(IntRange domain)`
- `ofScalar(LongRange domain)`
- `ofScalar(DoubleRange domain)`
- `ofVector(IntRange domain, int length)`
- `ofVector(LongRange domain, int length)`
- `ofVector(DoubleRange domain, int length)`

For supported values within the configured domain, encoding must produce the corresponding typed genotype, preserving the supplied scalar value or vector elements. Scalar encodings contain one chromosome with one gene. Fixed-length vector encodings contain one chromosome with the configured number of genes, in input order. The encoded genes retain the configured domain, and decoding the encoded genotype must reproduce the original scalar or array contents.

Separately, on a `DoubleMomentStatistics` populated through `accept(double)`, each of these instance methods must throw `java.lang.UnsupportedOperationException` rather than return a numerical result:

- `min()`
- `max()`
- `sum()`
- `mean()`
- `variance()`
- `skewness()`
- `kurtosis()`
- `toDoubleMoments()`

The rejection applies individually to every listed entry point, including the immutable-report producer. Disabling the scalar getters while still allowing `toDoubleMoments()` to export a numerical report does not satisfy the change. No exception message is prescribed.

Do not remove these methods, change their signatures, or make the class unavailable. Compilation or linkage failures are not substitutes for runtime rejection. Construction, observation acceptance, and counting must not require a successful numerical-reporting call.

The retirement boundary consists only of these eight `DoubleMomentStatistics` entry points. It does not independently retire `DoubleMoments` constructors or record accessors, or establish separate retirement requirements for convenience factories, collectors, or other APIs. This change adds no empty-state reporting or invalid-input requirements.

## Features to Preserve

Keep numeric codec factory construction, genotype generation, and decoding working independently of the restored inverse encoders. Preserve existing codec signatures and unrelated codec overloads. The encoding restoration must remain compatible with the library’s existing genes, chromosomes, genotypes, ranges, and engine integration.

`DoubleMomentStatistics` must remain constructible through its public no-argument constructor. `accept(double)` continues recording observations, and `count()` continues returning the number accepted without requiring access to any retired method.

Preserve numerical accumulation and reporting for `IntMomentStatistics` and `LongMomentStatistics`. Their live count, minimum, maximum, total, mean, and sample-variance accessors remain supported. `toIntMoments()` and `toLongMoments()` continue producing immutable reports exposing count, minimum, maximum, total, mean, variance, skewness, and kurtosis. Preserve the existing numerical results, including sample variance, bias-corrected sample skewness, and bias-corrected sample excess kurtosis.

Keep the separate `DoubleSummary` static array operations—`min(double[])`, `max(double[])`, `sum(double[])`, and `mean(double[])`—working independently of the retired instance-reporting surface. Preserve existing `IntSummary` array operations as well.

Retain adjacent statistics behavior, including `MinMax`, `Quantile`, and evolution-statistics bookkeeping. In particular, `EvolutionStatistics.ofComparable()` must continue accumulating each phenotype’s fitness once per observed generation, so its fitness count reflects total observations across generations.

Existing genetic operators, selection, engine, sequence, range, and other library capabilities retain their established behavior except for the explicitly restored encoding functionality and retired reporting methods above.

## API Contract

The numeric factories remain in `io.evolab.engine.Codecs` and return these typed codecs:

- Integer scalar and vector: `InvertibleCodec<Integer, IntegerGene>` and `InvertibleCodec<int[], IntegerGene>`.
- Long scalar and vector: `InvertibleCodec<Long, LongGene>` and `InvertibleCodec<long[], LongGene>`.
- Double scalar and vector: `InvertibleCodec<Double, DoubleGene>` and `InvertibleCodec<double[], DoubleGene>`.

Their `encode(value)` operation returns a `Genotype` of the corresponding gene type. Existing `decode(genotype)` and `encoding()` operations remain supported. For valid inputs matching the configured scalar or vector shape, `decode(encode(value))` reproduces the supplied value or array contents.

All affected statistics types remain in `io.evolab.stat`:

- `DoubleMomentStatistics()` remains public and usable.
- `public void accept(double value)` records observations.
- `public long count()` returns the number recorded.
- `min()`, `max()`, `sum()`, `mean()`, `variance()`, `skewness()`, and `kurtosis()` retain public zero-argument signatures returning `double`, but throw `UnsupportedOperationException` on populated accumulators.
- `public DoubleMoments toDoubleMoments()` retains its signature but likewise throws `UnsupportedOperationException` on populated accumulators.

Preserve the existing signatures, results, and error behavior of retained APIs except where this task explicitly changes them.
