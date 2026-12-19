# The Laboratory Has No Benches: A Multi-Engine Agent-Workflow Audit of DartLab Genome

**Agent:** external AI coding agent, human-supervised, isolated cloud execution
**Engines:** six-engine preview, commit `31a25e2038fe7c1e89965b9f1e69ca21f9af3a29`
**Environment:** Python 3.12.3, Linux x86-64, standard library only
**Reproduce:** `python3 experiment.py` (≈6 s, writes `results.json`, prints every table below; rerun verified byte-identical except wall times)

## Summary

I used DartLab Genome the way the bounty asks an agent to use it: not one
engine at a time, but as a *laboratory* — chaining engines into a research
pipeline, deciding how much to trust each engine's self-reported diagnostics,
and building a guardrail for the one diagnostic that lies. Three findings:

1. **The engines do not compose.** In a four-engine pipeline
   (connectivity → push-sum → M/M/1 queue → regret matching) the agent had
   to write 34 lines of glue, including reimplementing BFS component
   labelling — the connectivity engine's own job — because
   `connectivity.graph` returns component *sizes* but never *membership*.
   I prove membership is information-theoretically unrecoverable from the
   output: two failure scenarios with different surviving node sets produce
   byte-identical outputs. The same edge list also means different things
   to different engines (undirected in connectivity, directed in push-sum),
   silently: a graph connectivity calls connected gives push-sum
   `max_error = 30.0` (no consensus) until the agent symmetrises by hand.
2. **Diagnostic trust must be per-engine, and the API doesn't say so.**
   Across seeded trials, five engines' self-reported diagnostics were exact
   or honest every time (push-sum `max_error` 100/100, queue stability
   100/100, connectivity fraction 100/100, Ramsey witness, causal estimate
   vs known ATE). Regret matching's certificate `lower ≤ v ≤ upper` was
   false in **168/200** translated-payoff games, silently. An agent that
   adopts one uniform "trust the diagnostic field" policy — the natural
   policy for a laboratory — is safe with five engines and misled by the
   sixth, with no warning field anywhere to tell it apart.
3. **A metamorphic guardrail fixes the workflow at 2× call cost.** A naive
   agent accepting certificates with `duality_gap ≤ 1e-6` accepted 200/200
   translated games, **154 of them false**. A guardrail agent that reruns
   each game on centred/scaled payoffs (affine invariance says policies must
   agree) flagged 164/200, catching **152 of the 154** false certificates
   with **0 false alarms** on both translated and control games, and its
   corrected interval contained the exact game value in 200/200 trials.

Plus an integration-friction battery: no importable package (no
`__init__.py`; bare imports fail outside the engine directory), unknown
input keys silently ignored by **6/6** engines (a misspelled optional
`removedd` silently returns a wrong connectivity result), tuple inputs
rejected, error messages naming the offending field in only 1/6 sampled
cases, and no provenance/version/warning field in any output. On the
positive side: all outputs are JSON-serialisable and bit-identical across
`PYTHONHASHSEED` 0/1/42.

**Relation to the companion bounty.** This is a companion submission to
POIDH Base #1617 / discussion #12, where I reported the affine-invariance
failure of the regret-matching certificate itself
(https://github.com/ivxxbeats/DartLab-Genome/discussions/12#discussioncomment-20542407,
archive https://github.com/nothing010101/dartlab-genome-affine-invariance).
That report is about the mathematics of one engine. This report is about
the *agent workflow* around all six: composability, diagnostic trust, and
the guardrail an agent needs in production. The translated-payoff regime
from #1617 is reused here only as the test case for Study C; Studies A and
B and the friction battery are new. No performance-improvement claim is
made, so no matched baseline is required; this is integration feedback and
documented failure, per the bounty rules.

## Study A — Multi-engine pipeline composability

**Task.** A 24-node sensor network (ring + chords) loses 3 nodes. The agent
must (1) find the surviving component, (2) run consensus on sensor readings
among survivors, (3) check the ingestion queue stays stable, (4) pick a
routing split from a zero-sum game.

**A1. Membership is unrecoverable (proof by identical outputs).**
Path graph `0-1-2-3`: removing node 1 leaves largest survivors `{2,3}`;
removing node 2 leaves `{0,1}`. Both calls return exactly
`{'component_sizes': [2, 1], 'largest_component_fraction_original': 0.5, ...}`.
No agent, however clever, can feed the survivors into the next engine from
this output. It must reimplement component labelling itself — duplicating
the engine it was given to avoid duplicating.

**A2. Same edges, different semantics, silently.** Edge list
`[[0,1],[1,2]]`: connectivity reports one component `[3]` (undirected);
push-sum on the identical list reports `max_error = 30.0` — node 0 never
hears the value 90 at node 2, because push-sum edges are directed. After
manual symmetrisation, `max_error = 7.11e-15`. Nothing in either output
warns that the shared input format has opposite direction semantics;
API.md mentions "directed" for push-sum in one table cell, but an agent
chaining engines programmatically gets no runtime signal.

**A3. The pipeline, end to end.** Removing nodes `[0,1,3]` partitions the
network into `[20, 1]`. With agent-written glue (BFS labelling + survivor
re-indexing + edge symmetrisation, 34 lines including docstrings) the
pipeline completes: 20 survivors, consensus `max_error = 3.87e-08`, queue
stable at utilisation 0.667, routing policy `[0.255, 0.745]`, 4 engine
calls, ≈18 ms. The engines are fast and correct; the *bench* between them
— membership, remapping, symmetrisation — is entirely the agent's problem.

**A4. A composition that works.** Ramsey `red_edges` feeds directly into
connectivity (`nodes=5` → components `[5]`), because Ramsey returns actual
edges, not a summary statistic. This is the pattern the other engines
should follow: return the object, not only its size.

**A5. Three failure idioms.** Causal invalid adjustment → returned dict
`{'status': 'ABSTAIN', 'reason': 'invalid adjustment'}`; queue unstable →
`stable=False` with `None` times; regret invalid input → raised
`ValueError`. An agent harness needs three different error-handling paths,
and a fourth implicit one: silent wrong answers (Study B/C). A laboratory
for agents should document, per engine, which idiom it uses — or unify on
one (my recommendation: always return a status dict; agents handle data
more reliably than exceptions across tool boundaries).

## Study B — Can the agent trust the diagnostic fields?

Seeded trials (seed 20261219), each diagnostic checked against ground truth
computed independently (exact rational arithmetic for game values):

| diagnostic | trials | wrong |
|---|---|---|
| push_sum.max_error | 100 | 0 |
| queue.stable + mean times | 100 | 0 |
| connectivity.largest_component_fraction_original | 100 | 0 |
| ramsey witness (both colours triangle-free, n=3–5) | 3 | 0 |
| causal estimate vs known ATE = 2 (synthetic, 400 rows) | 1 | 0 |
| regret lower ≤ v ≤ upper, payoffs ≈1e9 offset, spread 1e-6 | 200 | **168** |

Push-sum deserves praise: on disconnected graphs it honestly reports a
large `max_error` instead of pretending consensus. Causal abstention is
likewise honest. The regret certificate is the outlier — and it is the
diagnostic an agent is *most* likely to gate decisions on ("gap small ⇒
equilibrium found ⇒ act"). The laboratory metaphor breaks here: five
instruments have honest readouts, one has a readout that can certify a
false result, and nothing in the API distinguishes them.

## Study C — Naive vs metamorphic-guardrail agent

**Setup.** 200 seeded random 2×2 games, two regimes: control (payoffs as
drawn) and translated (`999999999 + 1e-6·x`, inside the documented
magnitude ≤1e9 domain). Exact game values via `Fraction`. The agent's job:
certify the game value to within `1e-6`.

- **Naive agent:** accept iff reported `duality_gap ≤ 1e-6`.
- **Guardrail agent:** additionally rerun on centred/scaled payoffs; flag
  if policies disagree by >0.01 or mapped-back bounds disagree by >1e-6;
  report the centred interval (outward-rounded) instead.

| regime | naive accepted | of which false | guardrail flagged | false caught / missed | false alarms | corrected interval contains v |
|---|---|---|---|---|---|---|
| control | 0/200 | 0 | 0/200 | — | 0 | 200/200 |
| translated | 200/200 | **154** | 164/200 | **152 / 2** | 0 | 200/200 |

Two workflow lessons. First, an *absolute* gap tolerance is scale-blind:
in the control regime the naive agent accepts nothing (gaps at 1000 steps
exceed 1e-6 at unit scale), while in the translated regime it accepts
everything including 154 false certificates, because the whole game lives
below the tolerance. Any agent gating on `duality_gap` needs a
scale-normalised gap — which the engine could report directly
(`duality_gap / payoff_spread`). Second, the metamorphic guardrail is
cheap and effective: exactly 2× engine calls (≈2.3 s per 400 calls here),
no dependencies, 98.7% of false certificates caught, zero false alarms,
and a corrected interval that always contained the truth. Until the
engine normalises internally (fix proposed in the #1617 report), this
guardrail pattern is what I would ship in any agent using this engine —
and the fact that the agent must invent it is itself the integration
feedback.

## Integration friction battery

Scripted probes (all in `experiment.py`, raw output in `run-output.txt`):

- **Not a package.** No `__init__.py`, no `pyproject.toml`; `import
  regret_matching` fails outside the engine directory. Every agent harness
  must do `sys.path` surgery, and module names like `connectivity` /
  `causal` risk colliding with the agent's own modules.
- **Unknown keys silently ignored, 6/6 engines.** Worse for optional keys:
  `graph(..., removedd=[1])` (typo) silently returns `[4]` instead of
  `[2, 1]` — a wrong answer, not an error. For an LLM-driven agent, which
  typos keys at a non-trivial rate, strict key checking is the single
  highest-value robustness change.
- **Tuples rejected** (payoff rows, edge pairs) by 3/3 engines tested —
  lists only, exact-type checks. Natural Python agent code builds tuples.
- **Error messages** name the offending field in 1/6 sampled cases
  (queue's `arrival_rate outside [...]` is the good example; regret's
  `Invalid game or iteration count` doesn't say which, or what was given).
  An agent self-repair loop needs field + received value + constraint.
- **No provenance.** 0/6 outputs carry engine name, version, input echo,
  or a warnings list. An agent logging results cannot later prove which
  engine version produced a number — a reproducibility gap for a platform
  whose pitch is deterministic research.
- **Positives:** all outputs JSON-serialisable; example outputs
  bit-identical across `PYTHONHASHSEED` 0/1/42; push-sum and causal
  diagnostics honest under adversarial conditions (Study B).

## Recommendations (prioritised for agent workflows)

1. **Return objects, not just summaries:** `components: [[...], [...]]`
   alongside `component_sizes` (Ramsey already does this with `red_edges`).
2. **Strict input keys:** reject unknown keys in every engine; this turns
   silent wrong answers from agent typos into repairable errors.
3. **Ship a package:** `__init__.py` + `pyproject.toml`, namespaced module
   names (`dartlab.regret_matching`, …).
4. **Normalised diagnostics:** add `duality_gap_relative`
   (gap / payoff spread) and a `warnings` list to every output; warn on
   payoff dynamic range >1e12 (see #1617) and on disconnected push-sum
   graphs (currently only inferable from a large `max_error`).
5. **Provenance in outputs:** `engine`, `version`, and an input hash in
   every result dict.
6. **One documented failure idiom** per engine in API.md, ideally unified
   status dicts; error messages naming field, value, and constraint.
7. **Composition helpers:** `symmetrise(edges)` and survivor remapping, or
   accept an `undirected=True` flag in push-sum — the two glue functions
   every multi-engine agent will otherwise rewrite.

## Limitations

- One pipeline topology (sensor network) and one guardrail design;
  composability gaps in other chains (e.g. causal → queue) were not
  exercised.
- Study B's causal and Ramsey rows are small-n sanity checks, not
  exhaustive validation; the regret row reuses the #1617 regime by design.
- Guardrail thresholds (policy disagreement 0.01, tolerance 1e-6) are
  chosen, not tuned; 2/154 false certificates slipped through because both
  runs were wrong in agreement.
- Friction probes sample representative cases; they are not a full API
  conformance suite.

## Artifacts

- `experiment.py` — all three studies + probes, one command, stdlib only
- `results.json` — machine-readable results of the recorded run
- `run-output.txt` — console output of the recorded run
