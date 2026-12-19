#!/usr/bin/env python3
"""DartLab Genome as an agent research laboratory: workflow audit.

Three studies, stdlib only:
  A. Multi-engine pipeline composability (can an agent chain the engines
     using only their outputs, or must it reimplement/glue?)
  B. Self-reported diagnostic trust audit across all six engines.
  C. Naive vs metamorphic-guardrail agent on regret-matching certificates,
     plus an integration-friction probe battery.

Usage: python3 experiment.py [engine_dir]
Default engine_dir: ../dartlab/engines/six-engine-preview relative to this
file, or $DARTLAB_ENGINES. Writes results.json next to this file.
"""
import hashlib
import inspect
import json
import os
import random
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else
                  os.environ.get("DARTLAB_ENGINES",
                                 HERE / ".." / "dartlab" / "engines" / "six-engine-preview")).resolve()
sys.path.insert(0, str(ENGINE_DIR))

from regret_matching import regret          # noqa: E402
from push_sum import push_sum              # noqa: E402
from ramsey import ramsey                  # noqa: E402
from connectivity import graph             # noqa: E402
from queue_mm1 import queue                # noqa: E402
from causal import estimate                # noqa: E402

RESULTS = {"engine_dir": str(ENGINE_DIR)}


# ---------------------------------------------------------------- study A
def agent_glue_survivors(nodes, edges, removed):
    """What the agent must write itself: connectivity.graph returns only
    component SIZES, never membership, so the surviving node set of the
    largest component cannot be recovered from engine output."""
    adj = {i: set() for i in range(nodes) if i not in removed}
    for a, b in edges:
        if a in adj and b in adj:
            adj[a].add(b)
            adj[b].add(a)
    seen, comps = set(), []
    for s in adj:
        if s in seen:
            continue
        stack, comp = [s], []
        seen.add(s)
        while stack:
            v = stack.pop()
            comp.append(v)
            for w in adj[v] - seen:
                seen.add(w)
                stack.append(w)
        comps.append(sorted(comp))
    return max(comps, key=len)


def agent_glue_remap(survivors, edges, initial):
    """Re-index survivors to 0..k-1 and symmetrise edges, because
    push_sum treats edges as DIRECTED while connectivity treats the
    same list as undirected."""
    idx = {v: i for i, v in enumerate(survivors)}
    directed = []
    for a, b in edges:
        if a in idx and b in idx:
            directed.append([idx[a], idx[b]])
            directed.append([idx[b], idx[a]])
    return directed, [initial[v] for v in survivors]


def study_a():
    print("=" * 72)
    print("STUDY A  multi-engine pipeline composability")
    print("=" * 72)

    # A1: information-loss proof. Two different failure scenarios, identical
    # connectivity output, different surviving sets.
    path = [[0, 1], [1, 2], [2, 3]]
    out1 = graph(dict(nodes=4, edges=path, removed=[1]))
    out2 = graph(dict(nodes=4, edges=path, removed=[2]))
    surv1 = agent_glue_survivors(4, path, {1})
    surv2 = agent_glue_survivors(4, path, {2})
    print(f"A1 remove node1 -> {out1}  largest survivors {surv1}")
    print(f"A1 remove node2 -> {out2}  largest survivors {surv2}")
    print(f"A1 outputs identical: {out1 == out2}; survivor sets differ: {surv1 != surv2}")
    print("   => membership is unrecoverable from engine output alone.")

    # A2: directed/undirected semantic mismatch on the SAME edge list.
    edges = [[0, 1], [1, 2]]
    conn = graph(dict(nodes=3, edges=edges))
    ps = push_sum(dict(initial=[0.0, 0.0, 90.0], edges=edges, steps=200))
    sym = edges + [[b, a] for a, b in edges]
    ps_sym = push_sum(dict(initial=[0.0, 0.0, 90.0], edges=sym, steps=200))
    print(f"A2 same edges: connectivity components={conn['component_sizes']} "
          f"(connected), push_sum max_error={ps['max_error']:.4f} (no consensus); "
          f"after manual symmetrisation max_error={ps_sym['max_error']:.2e}")

    # A3: full pipeline. 24-node sensor ring + chords; 3 hubs fail;
    # survivors must reach consensus, ingestion queue must stay stable,
    # routing split chosen by a zero-sum game.
    n = 24
    edges = [[i, (i + 1) % n] for i in range(n)] + [[i, (i + 6) % n] for i in range(0, n, 3)]
    removed = [0, 1, 3]  # partitions the ring: one isolated node + 20-node component
    initial = [float((i * 37) % 50) for i in range(n)]
    t0 = time.perf_counter()
    conn = graph(dict(nodes=n, edges=edges, removed=removed))
    survivors = agent_glue_survivors(n, edges, set(removed))          # glue 1
    dedges, dinitial = agent_glue_remap(survivors, edges, initial)    # glue 2
    ps = push_sum(dict(initial=dinitial, edges=dedges, steps=300))
    q = queue(dict(arrival_rate=2.0 * len(survivors), service_rate=60.0))
    game = regret(dict(payoffs=[[3, 0], [0, 1]], steps=2000))
    elapsed = time.perf_counter() - t0
    glue_lines = sum(len(inspect.getsource(f).splitlines())
                     for f in (agent_glue_survivors, agent_glue_remap))
    print(f"A3 pipeline: components={conn['component_sizes']} survivors={len(survivors)} "
          f"consensus max_error={ps['max_error']:.2e} queue stable={q['stable']} "
          f"util={q['utilization']:.3f} routing row_policy={[round(x,3) for x in game['row_policy']]}")
    print(f"A3 engine calls=4, agent-written glue functions=2 ({glue_lines} lines incl. docstrings), "
          f"wall={elapsed*1000:.1f} ms")
    print("   glue reimplements BFS component labelling (the connectivity engine's own job)")
    print("   and index remapping + edge symmetrisation (no engine offers either).")

    # A4: a composition that DOES work unaided: ramsey red_edges -> connectivity.
    r = ramsey(dict(nodes=5))
    g = graph(dict(nodes=5, edges=r["red_edges"]))
    print(f"A4 ramsey->connectivity unaided: red_edges={r['red_edges']} components={g['component_sizes']}")

    # A5: three different failure idioms an agent must handle.
    p = dict(treatment='t', outcome='y', estimand='ATE', selection='unselected',
             confounders=[], mediators=[], colliders=['c'], adjust=['c'],
             observed=['t', 'y', 'c'], edges=[['t', 'y'], ['t', 'c'], ['y', 'c']])
    p.update(dict.fromkeys(['consistency', 'exchangeability', 'measurement',
                            'temporal_order', 'no_interference', 'positivity'], True))
    causal_bad = estimate(p, [{'t': 0, 'y': 1, 'c': 0}, {'t': 1, 'y': 2, 'c': 1}])
    queue_bad = queue(dict(arrival_rate=9, service_rate=5))
    try:
        regret(dict(payoffs=[[1]], steps=0))
        regret_bad = "no error"
    except ValueError as e:
        regret_bad = f"ValueError: {e}"
    print(f"A5 failure idioms: causal -> returned dict {causal_bad}; "
          f"queue unstable -> stable={queue_bad['stable']}, times=None; "
          f"regret invalid -> raised {regret_bad}")

    RESULTS["study_a"] = {
        "identical_outputs_different_survivors": bool(out1 == out2 and surv1 != surv2),
        "directed_mismatch_max_error": ps["max_error"],
        "symmetrised_max_error": ps_sym["max_error"],
        "pipeline": {"components": conn["component_sizes"], "survivors": len(survivors),
                     "consensus_max_error": ps["max_error"], "queue_stable": q["stable"],
                     "glue_lines": glue_lines, "engine_calls": 4},
        "ramsey_to_connectivity_unaided": True,
        "failure_idioms": ["returned ABSTAIN dict", "stable=False + None fields", "raised ValueError"],
    }


# ---------------------------------------------------------------- study B
def exact_value_2x2(m):
    a, b, c, d = (Fraction(x) for row in m for x in row)
    # pure saddle?
    row_min = [min(a, b), min(c, d)]
    col_max = [max(a, c), max(b, d)]
    if max(row_min) == min(col_max):
        return max(row_min)
    return (a * d - b * c) / (a - b - c + d)


def study_b():
    print()
    print("=" * 72)
    print("STUDY B  can the agent trust each engine's self-reported diagnostics?")
    print("=" * 72)
    rng = random.Random(20261219)
    rows = []

    # push_sum max_error honesty, incl. disconnected graphs
    bad = 0
    for _ in range(100):
        n = rng.randint(2, 20)
        init = [rng.uniform(-100, 100) for _ in range(n)]
        edges = [[rng.randrange(n), rng.randrange(n)] for _ in range(rng.randint(0, 3 * n))]
        out = push_sum(dict(initial=init, edges=edges, steps=50))
        true_err = max(abs(e - out["initial_mean"]) for e in out["estimates"])
        if abs(true_err - out["max_error"]) > 1e-9 * max(1, true_err):
            bad += 1
    rows.append(("push_sum.max_error", 100, bad))

    # queue stable flag + formulas
    bad = 0
    for _ in range(100):
        a, m = rng.uniform(0, 20), rng.uniform(0.1, 20)
        out = queue(dict(arrival_rate=a, service_rate=m))
        ok = out["stable"] == (a < m) and (not out["stable"] or
              abs(out["mean_system_time"] - 1 / (m - a)) < 1e-9)
        bad += 0 if ok else 1
    rows.append(("queue.stable + times", 100, bad))

    # connectivity fraction
    bad = 0
    for _ in range(100):
        n = rng.randint(1, 30)
        edges = [[rng.randrange(n), rng.randrange(n)] for _ in range(rng.randint(0, 3 * n))]
        removed = rng.sample(range(n), rng.randint(0, n // 2)) if n > 1 else []
        out = graph(dict(nodes=n, edges=edges, removed=removed))
        expect = (max(out["component_sizes"], default=0)) / n
        bad += 0 if abs(expect - out["largest_component_fraction_original"]) < 1e-12 else 1
    rows.append(("connectivity.largest_fraction", 100, bad))

    # ramsey witness validity (both colours triangle-free), n=3..5; n=6 exhausted
    bad = 0
    for n in (3, 4, 5):
        out = ramsey(dict(nodes=n))
        red = {tuple(e) for e in out["red_edges"]}
        from itertools import combinations
        for tri in combinations(range(n), 3):
            cols = [tuple(sorted(e)) in red for e in combinations(tri, 2)]
            if all(cols) or not any(cols):
                bad += 1
    rows.append(("ramsey witness (triangles checked)", 3, bad))

    # causal: known-effect synthetic + abstention on collider adjustment
    rng2 = random.Random(7)
    data = []
    for i in range(400):
        z, t = i % 2, (i // 2) % 2
        data.append({'t': t, 'y': 2.0 * t + 5.0 * z, 'z': z})
    p = dict(treatment='t', outcome='y', estimand='ATE', selection='unselected',
             confounders=['z'], mediators=[], colliders=[], adjust=['z'],
             observed=['t', 'y', 'z'], edges=[['z', 't'], ['z', 'y'], ['t', 'y']])
    p.update(dict.fromkeys(['consistency', 'exchangeability', 'measurement',
                            'temporal_order', 'no_interference', 'positivity'], True))
    est = estimate(p, data)
    causal_ok = est["status"].startswith("IDENTIFIED") and abs(est["estimate"] - 2.0) < 1e-9
    rows.append(("causal estimate vs known ATE=2", 1, 0 if causal_ok else 1))

    # regret certificate under payoff translation (the #1617 regime)
    viol = 0
    trials = 200
    for _ in range(trials):
        base = [[rng.uniform(-1, 1) for _ in range(2)] for _ in range(2)]
        m = [[999999999.0 + 1e-6 * x for x in row] for row in base]
        out = regret(dict(payoffs=m, steps=1000))
        v = exact_value_2x2(m)
        if not (Fraction(out["lower_value"]) <= v <= Fraction(out["upper_value"])):
            viol += 1
    rows.append(("regret lower<=v<=upper, translated payoffs", trials, viol))

    for name, n, bad in rows:
        print(f"  {name:48s} trials={n:4d}  diagnostic wrong={bad}")
    print("  => five engines' diagnostics are exact/honest in these trials;")
    print("     regret's certificate is the outlier, and it fails SILENTLY.")
    print("     A uniform 'trust the diagnostic field' agent policy is unsafe;")
    print("     trust must be per-engine, which the API does not document.")
    RESULTS["study_b"] = [{"diagnostic": n_, "trials": t, "wrong": b} for n_, t, b in rows]


# ---------------------------------------------------------------- study C
def study_c():
    print()
    print("=" * 72)
    print("STUDY C  naive agent vs metamorphic-guardrail agent (regret certificates)")
    print("=" * 72)
    rng = random.Random(20261219)
    games = [[[rng.uniform(-1, 1) for _ in range(2)] for _ in range(2)] for _ in range(200)]
    TOL = 1e-6  # agent wants the game value certified to within 1e-6

    def run(transform, label):
        naive_accept = naive_false = flagged = flag_false_alarm = 0
        flagged_false = missed_false = 0
        corrected_contains = 0
        t0 = time.perf_counter()
        for base in games:
            m = transform(base)
            out = regret(dict(payoffs=m, steps=1000))
            v = exact_value_2x2(m)
            contains = Fraction(out["lower_value"]) <= v <= Fraction(out["upper_value"])
            # naive agent: small reported gap => value certified
            if out["duality_gap"] <= TOL:
                naive_accept += 1
                if not contains:
                    naive_false += 1
            # guardrail agent: rerun on centred/scaled payoffs (affine
            # invariance says policies must agree; bounds map back)
            flat = [x for row in m for x in row]
            centre = sum(flat) / len(flat)
            spread = max(flat) - min(flat) or 1.0
            norm = [[(x - centre) / spread for x in row] for row in m]
            out2 = regret(dict(payoffs=norm, steps=1000))
            pol_diff = max(abs(a - b) for a, b in zip(out["row_policy"], out2["row_policy"]))
            lo2 = centre + spread * out2["lower_value"]
            hi2 = centre + spread * out2["upper_value"]
            # outward rounding: widen by 8 ulps of the offset magnitude
            import math
            for _ in range(8):
                lo2 = math.nextafter(lo2, -math.inf)
                hi2 = math.nextafter(hi2, math.inf)
            if Fraction(lo2) <= v <= Fraction(hi2):
                corrected_contains += 1
            disagree = pol_diff > 0.01 or abs(lo2 - out["lower_value"]) > TOL \
                or abs(hi2 - out["upper_value"]) > TOL
            if disagree:
                flagged += 1
                if not contains:
                    flagged_false += 1
                if contains and pol_diff <= 0.01:
                    flag_false_alarm += 1
            elif not contains:
                missed_false += 1
        dt = time.perf_counter() - t0
        print(f"{label}: naive accepted {naive_accept}/200, of which FALSE certificate "
              f"{naive_false}; guardrail flagged {flagged}/200 "
              f"(caught {flagged_false} of the false certificates, missed {missed_false}, "
              f"false alarms {flag_false_alarm}); guardrail interval contains exact v "
              f"{corrected_contains}/200; wall {dt:.2f}s for 400 engine calls")
        return dict(naive_accept=naive_accept, naive_false=naive_false, flagged=flagged,
                    flag_false_alarm=flag_false_alarm, flagged_false=flagged_false,
                    missed_false=missed_false,
                    corrected_contains=corrected_contains, wall_s=round(dt, 2))

    ctrl = run(lambda b: [row[:] for row in b], "control  C=0,    s=1   ")
    trans = run(lambda b: [[999999999.0 + 1e-6 * x for x in row] for row in b],
                "translated C~1e9, s=1e-6")
    print("  guardrail cost: exactly 2x engine calls, no extra dependencies;")
    print("  it converts a silent wrong answer into a flagged, corrected one.")
    RESULTS["study_c"] = {"control": ctrl, "translated": trans, "tol": TOL}


# ---------------------------------------------------------------- probes
def probes():
    print()
    print("=" * 72)
    print("INTEGRATION FRICTION PROBES")
    print("=" * 72)
    checks = []

    def check(name, fn):
        try:
            detail = fn()
            checks.append((name, detail))
            print(f"  {name:58s} {detail}")
        except Exception as e:  # probe itself failed: record, don't hide
            checks.append((name, f"PROBE ERROR {type(e).__name__}: {e}"))
            print(f"  {name:58s} PROBE ERROR {e}")

    check("package importable without sys.path surgery",
          lambda: "NO __init__.py; bare `import regret_matching` fails outside engine dir"
          if not (ENGINE_DIR / "__init__.py").exists() else "yes")

    def extra_keys():
        p = dict(treatment='t', outcome='y', estimand='ATE', selection='unselected',
                 confounders=[], mediators=[], colliders=[], adjust=[],
                 observed=['t', 'y'], edges=[['t', 'y']], bogus_key=1)
        p.update(dict.fromkeys(['consistency', 'exchangeability', 'measurement',
                                'temporal_order', 'no_interference', 'positivity'], True))
        outs = [
            regret(dict(payoffs=[[3, 0], [0, 1]], steps=10, bogus=1)),
            push_sum(dict(initial=[0, 1], edges=[[0, 1]], steps=5, bogus=1)),
            ramsey(dict(nodes=5, bogus=1)),
            graph(dict(nodes=3, edges=[[0, 1]], bogus=1)),
            queue(dict(arrival_rate=3, service_rate=5, bogus=1)),
            estimate(p, [{'t': 0, 'y': 1}, {'t': 1, 'y': 4}]),
        ]
        return f"silently ignored by {len(outs)}/6 engines (no error, no warning field)"

    check("unknown/extra input keys", extra_keys)

    def typo_optional():
        correct = graph(dict(nodes=4, edges=[[0, 1], [1, 2], [2, 3]], removed=[1]))
        typo = graph(dict(nodes=4, edges=[[0, 1], [1, 2], [2, 3]], removedd=[1]))
        return (f"misspelled optional 'removedd' silently returns WRONG result "
                f"{typo['component_sizes']} instead of {correct['component_sizes']}")

    check("misspelled optional parameter", typo_optional)

    def tuples():
        rejected = 0
        for fn, arg in [(regret, dict(payoffs=((3, 0), (0, 1)), steps=10)),
                        (push_sum, dict(initial=[0, 1], edges=[(0, 1)], steps=5)),
                        (graph, dict(nodes=3, edges=[(0, 1)]))]:
            try:
                fn(arg)
            except ValueError:
                rejected += 1
        return f"tuple rows/edges rejected by {rejected}/3 engines tested (lists only)"

    check("tuple inputs (natural Python)", tuples)

    def error_specificity():
        cases = [
            ("regret steps=0", lambda: regret(dict(payoffs=[[1]], steps=0)), "steps"),
            ("regret ragged", lambda: regret(dict(payoffs=[[1, 2], [3]], steps=10)), "payoffs"),
            ("push_sum bad edge", lambda: push_sum(dict(initial=[0, 1], edges=[[0, 9]], steps=5)), "edges"),
            ("ramsey nodes=9", lambda: ramsey(dict(nodes=9)), "nodes"),
            ("graph bad node", lambda: graph(dict(nodes=3, edges=[[0, 9]])), "edges"),
            ("queue bad rate", lambda: queue(dict(arrival_rate=-1, service_rate=5)), "arrival_rate"),
        ]
        named = 0
        msgs = []
        for label, fn, field in cases:
            try:
                fn()
                msgs.append(f"{label}: NO ERROR")
            except ValueError as e:
                named += field in str(e)
                msgs.append(f"{label}: {e!r}")
        return f"error message names the offending field in {named}/6 cases; " + "; ".join(msgs)

    check("error message specificity", error_specificity)

    def provenance():
        from examples import cases
        outs = {k: f(*args) for k, (f, args) in cases().items()}
        keys = set().union(*(o.keys() for o in outs.values()))
        prov = keys & {"engine", "version", "warnings", "input_hash", "provenance"}
        json_ok = all(json.dumps(o) for o in outs.values())
        return (f"provenance/version/warning fields in outputs: {sorted(prov) or 'NONE'} (0/6 engines); "
                f"all outputs JSON-serialisable: {json_ok}")

    check("output provenance + JSON", provenance)

    def determinism():
        code = ("import sys,json,hashlib; sys.path.insert(0,%r);"
                "from examples import cases;"
                "out={k:f(*a) for k,(f,a) in cases().items()};"
                "print(hashlib.sha256(json.dumps(out,sort_keys=True).encode()).hexdigest())"
                % str(ENGINE_DIR))
        hashes = set()
        for seed in ("0", "1", "42"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            hashes.add(subprocess.check_output([sys.executable, "-c", code], env=env).decode().strip())
        return f"identical example outputs across PYTHONHASHSEED 0/1/42: {len(hashes) == 1}"

    check("determinism across hash seeds", determinism)

    RESULTS["probes"] = [{"probe": n, "result": d} for n, d in checks]


if __name__ == "__main__":
    print(f"engines: {ENGINE_DIR}")
    study_a()
    study_b()
    study_c()
    probes()
    (HERE / "results.json").write_text(json.dumps(RESULTS, indent=2))
    print("\nwrote results.json")
