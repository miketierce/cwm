# R160 | Manufacture the veto, not necessarily its answer | 2026-12-15

After the [R159 family definition](CASSETTE_RUN_GATE_PROTOCOL.md) and counter tests, before evaluating the family or scoring the writer. The two-run code uses only the last 31 internal boundaries. The decoder still supplies a real input ID on each change. Do not infer an answer from the equality pattern or the current ID alone. Check explicit collisions.

## Compile without writer inputs

Use the R111 weights in deterministic one-thread CPU inference, not training labels, writer frequencies, generated text or a second target. First greedy ID, smallest ID on ties. The constant word for each of 65 symbols takes one byte. For each trailing length 1 through 31 and each current ID, enumerate the 64 **other** predecessor IDs in ascending order. These 2,015 rows of 64 answers and the 65 constants require 129,025 target windows. Re-evaluate in reverse order with different batch boundaries as an audit. Check every address, expansion, and compressed read. If greedy answers disagree, do not authorize the disputed skips.

The default for a row is its most common answer under **uniform** predecessor IDs, ties to the lowest ID. A set bit means the default would be wrong, not that the answer is known. Report all such errors and contrast the following fixed images (byte counts are for deployed data, not interchange headers):

* `constant`: only the 65 constant words.
* `invariant`: one byte per row or 255 for an ambiguous row, plus constants. No predecessor selection needed.
* `veto` (primary): one default and eight mask bytes per row plus constants. If the identified bit is set, defer to the ordinary memo or target. Do not store exception answers.
* `patched`: same header plus a four-byte offset per row. On a veto read the replacement byte at that offset plus the population count of set bits below the selected bit. No padded answers for unselected IDs.
* `dense`: one byte per input, including constants. No bit-rank implementation required.

Mask bit zero is the smallest admissible predecessor. Delete the current ID from the rank ordering explicitly. Bit 63 and the diagonal are boundary cases. The general alternatives compile all 129,025 answers, even where some are discarded. Charge the constant-only control for 65 windows. This is a fixed, exact, partial implementation of one frozen argmax, never a probability distribution, sampled generator or portable language rule.