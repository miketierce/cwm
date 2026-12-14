# R111 | Freeze a late-choice draft | 2026-12-14

After [R110](lab_diary_20261214_complement.md). The search is for a useful point in the language-model lifecycle. Augmenting a wire is one possible implementation, not the research objective. The Taalas analogy is model-specific compilation after training. It does not imply that this plate stores weights.

## Job fixed before scoring

At deployment, can a small **frozen** table predict one step beyond the token currently being computed? For a visible context `x`, the frozen greedy target emits `y = T(x)`. The answer to predict is `z = T(x,y)`, not the next character printed in the corpus. Before y exists the table can prepare two candidates for z. After y arrives a single bit can choose one. The ordinary target must verify the draft; a rejection returns its own z. Count every request, including unseen suffixes, branch misses and rejected drafts. No credit for a target call saved unless a real verifier can actually skip work.

Use the existing local Tiny Shakespeare text, byte alphabet fixed as in the earlier character studies. Contiguous 80% target training, 10% table compilation, 10% evaluation. No window crosses a split. Train one small causal transformer locally, then freeze it **before** building the table. No plate fit inside trainable projections. This is a language-model proxy, not an LLM throughput test. No acquisition, network, firmware or fabrication.

Primary quality diagnostic: exact greedy draft acceptance, all requests. Require at least five percentage points over an unconditional pre-arrival draft for the late bit to merit investigation. Report the best simple digital implementation with y available, including a direct ROM indexed after y; it need not precompute two answers. Verify exact output after fallback. Do not pass the actual z to a router. Check both held-out text contexts and a separate rollout with model-generated histories.

Keep **complete energy per correct, on-time result** as the system test, one 480-cycle service interval at the historical carrier for the candidate block. Include both the ordinary target and verification or rejection work in any end-to-end saving claim. Keep physical timing, measured energy and integrated decoder speed open unless demonstrated. Identify what is fixed in software, what is transmitted and what is fixed by the material.

Use the R106 forbidden joins as a coding constraint, not as a deterministic bit flip. The late address must remain unknown at launch. Compare an unconstrained encoding, a rule derived from the failures and the equivalent electronic selection. Require positive joint signed margins on both archived substitutions for any claimed robust routing. Preserve failed cases.

## Frozen target and traces

Train once on CPU (seed 20270414, one thread), two pre-normalized causal transformer layers, four heads, width 64, feed-forward width 128, context 32, no dropout. AdamW, 0.003, 2,048 batches of 32 random contiguous training windows, next-byte cross-entropy. No checkpoint selection. Record weights and hashes. Score target perplexity separately from agreement with the target. This character-scale model is a proxy for a pipeline position, not evidence of large-model quality.

Compile from every complete 32-byte window in the middle split. Score every complete window of the final split and 64 equally spaced held-out prompts with 64 successive two-token greedy requests each. The second target call drops the oldest token and appends **the target's y**, never the next byte of the corpus. Continue rollouts with the verified pair, not an unchecked proposal. Report repeated contexts; a greedy loop is not many independent successes. These traces measure possible acceptance, not a batched speculative serving implementation.

## Compiler and controls

For each last-two-byte suffix `(u,v)` compile the best unconditional z and a three-field row `(trigger, normal, exception)`. Optimize agreement with the frozen target over all tests `y == trigger`, choosing the most frequent z on each side. Ties use ascending byte ID. If there is no strict gain, store the unconditional answer on both sides. Back off unseen suffixes to `v` then global. No labels from the last split enter compilation. Use the same fallback for a blind three-byte suffix comparison. The five-point test uses the same-key blind table, on **each** evaluation stream.

Also tabulate z after y using just y, `(v,y)` or `(u,v,y)` with successively shorter backoffs, plus a direct mux on the identical three-field row. A `(v,y)` table has the same number of **rows** as the early table and needs only one output per row. Include an in-suffix shuffle of the arriving y as a negative control. Report target agreement before verification separately from the verified output. Break down late choice as blind misses rescued minus new misses introduced. Keep the target and tables fixed after compilation.