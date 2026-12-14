# Vector lookup workload screen

**2026-11-23. Provisional workload, not a demonstrated orbital requirement.**

This is the workload-first step of the
[reviewed direction](WAVE_LOOKUP_DECISION_20261122.md). It does not reopen
resonance, magnetic-switch or other component experiments.

## Question

How demanding is read-mostly top-k image-descriptor retrieval when a competent
digital exact and approximate index is allowed? What accuracy, latency and
storage target would a persistent physical implementation actually need to beat?

The possible application is searching an onboard visual archive for similar
features. ANN_SIFT10K is only a public proxy. It is not satellite imagery,
a production vector database, an orbital power measurement or customer evidence.
A passing proxy result cannot close those application gates.

## Frozen screen

| Item | Choice |
| --- | --- |
| Dataset | Public ANN_SIFT10K / SIFT-small, CC0 per the publisher |
| Base | 10,000 vectors, 128 components, digital-native float32 input |
| Queries | 100 provided queries, deterministic 50/50 validation/test split |
| Metric | Squared Euclidean distance; no per-vector normalization |
| Output | Top 10 neighbor IDs plus distances |
| Primary accuracy | Mean ID-set recall@10 >=0.95 on validation and held-out queries |
| Secondary accuracy | 1-nearest-neighbor present in returned top 10, matching the publisher's recall convention |
| Latency screen | Warm single-query p95 <=1 ms on the recorded local CPU; not a spacecraft requirement |
| Query-rate scenario | 1,000 queries/s, used only to discuss future amortization |
| Updates | Fixed database per run; record index build and serialized size separately |
| Exact baselines | Vectorized exact Euclidean search and hnswlib's compiled brute-force index |
| Approximate baseline | hnswlib 0.8.0, M=16, ef_construction=100, single-threaded builds and search |
| Index seeds | 20261123, 20261124, 20261125 |
| Search settings | ef=10,20,40,80,160; choose lowest mean validation latency meeting recall on all three seeds |
| Timing | Separate warm single-query latency and batch throughput; repeated timing is not extra accuracy data |
| Precision screen | 2,4,6,8-bit global uniform quantization, range fitted only to base vectors |

The tiny query set is a feasibility screen, not certification of 95% deployment
recall. Preserve per-query outcomes and query-level uncertainty. Disclose ties at
the top-10 boundary rather than treating alternate tied IDs as a physics error.
Index parameters cannot be retuned using the held-out test queries.

## Source and cost boundaries

Publisher: http://corpus-texmex.irisa.fr/ . The archive's SHA-256, byte count and
published nearest-neighbor checks are recorded before scoring. The publisher's
HTTP catalogue links an anonymous FTP archive. HTTPS hostname certificates failed
verification; use the explicitly published FTP numeric archive, never disable TLS
verification, and do not claim its recorded
hash authenticates the publisher. Archive paths are not extracted to disk.

CPU timings, construction time and index byte counts are measured locally.
Energy is unmeasured. Do not multiply Python runtime by an arbitrary power and
call that a chip-energy result. Idle, persistent storage, cold start, updates,
radiation protection and transfer overhead remain open for both architectures.

Quantization is a digital sensitivity test, not physical programming precision.
Source SIFT descriptors may already be discretized; inspect and report that fact.
No fabricated nonvolatile weight cell or analog readout is assumed by this screen.

## Decision rule

If an accurate digital index already meets the provisional latency screen, do
not design hardware simply to reproduce that function. The next gate is either
a real larger workload that stresses the index or a device-consistent total-cost
estimate with a plausible margin over it. Do not extrapolate the 10,000-vector
case to millions of vectors without data.

If neither exact nor approximate search meets the screen, first identify why
and verify that the implementation, data and baseline are competent. It is not
automatically a physical-computing opportunity.

Material selection remains downstream. A future candidate still must specify
the persistent state, how it is programmed, and how its loss/noise/precision and
readout cost meet the workload together.

## First results

The [first benchmark report](../data/results/vector_lookup/sift_small_20261123/report.md)
contains the frozen protocol, source hash, per-query results and timing samples.
The publisher's top-10 distances matched independently computed exact distances.

- Validation selected HNSW ef=20. On the 50 held-out queries, all three index
	seeds achieved 97.2% mean ID-set recall@10. Warm single-query medians were
	26.6-26.9 us and p95 values were 35.1-39.7 us on the recorded one-thread host.
- Cached NumPy exact search achieved 100% recall with a 142 us median and
	187 us p95. The included compiled brute-force implementation was slower here;
	use the fastest applicable baseline, not whichever makes hardware look better.
- HNSW serialized size was about 6.60 MB, including its vectors, versus a
	5.12 MB raw float32 database. Construction took about 0.97-1.33 s.
- The 6-bit global quantizer retained 95.6% held-out recall; 4 bits retained
	90.0%. These are sensitivity results, not a physical storage specification.
- Source descriptors are integer-valued in [0,180] and fit losslessly in native
	unsigned 8-bit storage. The report's 8-bit quantizer instead uses 256 equally
	spaced levels over [0,180], so its rounding loss does not mean that native
	8-bit representation is insufficient. No query components were clipped.

**Decision:** the small public proxy exposes no unmet functional need for a new
lookup apparatus. Do not choose a material or infer an energy advantage from it.
The next informative baseline step is a larger instance of the same search task,
with more independent queries and explicit memory/update constraints, or a real
orbital workload supplied by an intended user. Do not extrapolate the present
latency to that larger case. The application's relevance, physical persistent
state and complete energy comparison remain unresolved.