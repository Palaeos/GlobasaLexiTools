"""Certify (bound) the letter -> codeword assignment of code_assign.py (user-approved 2026-12-09).

The objective is cost(a) = sum_i U[i, a_i] + sum_t sum_ij W_t[i, j] Tab_t[a_i, a_j] with every term >= 0 and a
injective assignment a_i in A_i (allowed codewords of letter i). Dropping non-negative terms lowers the optimum, so every
relaxation below is a valid lower bound; the incumbent minus the best bound is a certified gap.

1. Dominance pruning (Gilmore-Lawler per fixed (letter, codeword), iterated): LB(i, c) = U[i, c] + the cheapest
   injective placement of the other letters given a_i = c (one linear assignment, the pair terms among the others
   split half to each endpoint). A codeword with LB(i, c) > incumbent cannot be in any better assignment: pruned;
   the domains shrink, the bounds tighten, repeat. min_c LB(i, c) is a bound for every i (branching on i).
2. Sparsified exact model (John and Karrenbauer 2019, dynamic sparsification): CP-SAT over the pruned domains with the
   pair products of a growing set S of letter pairs (RLT-1 equalities); the pairs outside S enter only through their
   per-codeword minima (half to each endpoint). Optimum = a lower bound; if its assignment is better than the
   incumbent under the full objective the incumbent improves. S grows with the pairs the model's optimum omits most.
"""
import itertools
import time

import numpy as np
from scipy.optimize import linear_sum_assignment

BIG = 1e6


class Problem:
    def __init__(self, T, U, allowed):
        self.NL, self.NC = U.shape
        self.T, self.allowed = T, allowed
        # diagonal terms (a letter followed by itself) are unary
        self.U = np.array(U, float) + sum(np.diag(Wt)[:, None] * np.diag(Tt)[None, :] for Wt, Tt in T)
        self.W = [(Wt - np.diag(np.diag(Wt)), Tt) for Wt, Tt in T]
        self.A = [np.flatnonzero(allowed[i]) for i in range(self.NL)]

    def cost(self, a):
        c = sum(self.U[i, a[i]] for i in range(self.NL))
        for Wt, Tt in self.W:
            c += (Wt * Tt[np.ix_(a, a)]).sum()
        return float(c)

    def pair(self, i, j, Ai, Aj):
        """P_ij over codeword lists Ai, Aj (i != j): the cost of the pair (i, j) as the sum of both ordered terms."""
        out = 0.
        for Wt, Tt in self.W:
            if Wt[i, j]:
                out = out + Wt[i, j] * Tt[np.ix_(Ai, Aj)]
            if Wt[j, i]:
                out = out + Wt[j, i] * Tt[np.ix_(Aj, Ai)].T
        return np.zeros((len(Ai), len(Aj))) + out


def pair_minima(P, A):
    """m_ij(c) = min over d in A_j, d != c of P_ij(c, d); m_ji(d) likewise (both over the current domains)."""
    n = len(A[0])
    pm = {}
    for i in range(P.NL):
        for j in range(i + 1, P.NL):
            M = P.pair(i, j, A[i], A[j])
            same = A[i][:, None] == A[j][None, :]          # injective: a_i != a_j
            Mm = np.where(same, np.inf, M)
            pm[i, j] = (Mm.min(1), Mm.min(0), M)
    return pm


def dominance(P, inc, rounds=8, verbose=True, eps=1e-9):
    """Iterated per-(letter, codeword) Gilmore-Lawler pruning. Returns the domains (lists of codeword ids) and the
    best branching bound max_i min_c LB(i, c)."""
    A = [a.copy() for a in P.A]
    best_branch = 0.
    for rnd in range(rounds):
        pm = pair_minima(P, A)
        # half-minima of the pair terms (i, k) as seen from letter j at codeword d: Mh[j][k][d]
        mh = {}
        for (i, j), (mi, mj, _) in pm.items():
            mh[i, j], mh[j, i] = mi, mj
        LB = [np.full(len(A[i]), np.inf) for i in range(P.NL)]
        for i in range(P.NL):
            others = [j for j in range(P.NL) if j != i]
            # per other letter j, per its codeword d: U + half-minima over k != i, j
            base = {}
            for j in others:
                v = P.U[j, A[j]].copy()
                for k in others:
                    if k != j:
                        v = v + .5 * mh[j, k]
                base[j] = v
            Pi = {j: (P.pair(i, j, A[i], A[j]) if i < j else pm[j, i][2].T) for j in others}
            for ci, c in enumerate(A[i]):
                # rows: letters j, columns: union of codewords; BIG where not allowed / equal to c
                cols = np.unique(np.concatenate([A[j] for j in others]))
                pos = {d: k for k, d in enumerate(cols)}
                Cm = np.full((len(others), len(cols)), BIG)
                for r, j in enumerate(others):
                    cj = pos_idx = np.fromiter((pos[d] for d in A[j]), int, len(A[j]))
                    row = base[j] + Pi[j][ci]
                    row = np.where(A[j] == c, BIG, row)
                    Cm[r, cj] = row
                r_, c_ = linear_sum_assignment(Cm)
                tot = Cm[r_, c_].sum()
                LB[i][ci] = P.U[i, c] + tot if tot < BIG / 2 else np.inf
        new_A = [A[i][LB[i] <= inc + eps] for i in range(P.NL)]
        best_branch = max(best_branch, max(float(LB[i].min()) for i in range(P.NL)))
        if verbose:
            print(f"  dominance round {rnd}: domains " + " ".join(str(len(a)) for a in new_A)
                  + f"; branching bound {best_branch:.6f} (incumbent {inc:.6f})", flush=True)
        if all(len(a) == len(b) for a, b in zip(A, new_A)):
            A = new_A
            break
        A = new_A
    return A, best_branch, LB


def sparsified(P, A, inc, a0, time_limit=300, rounds=6, scale=1e7, init_pairs=30, add_pairs=30, workers=2, verbose=True):
    """CP-SAT with dynamic sparsification over the pruned domains. Returns (lower bound, best assignment, its cost,
    whether the model was solved to optimality in its last round)."""
    from ortools.sat.python import cp_model
    NL = P.NL
    pm = pair_minima(P, A)
    all_pairs = list(pm)
    # forbidden codeword pairs: any assignment containing one costs more than the incumbent
    inc_a, inc_c = np.array(a0), inc
    # significance of a pair: its cost at the incumbent plus the spread of its table
    sig = {pr: float(pm[pr][2].mean() - min(pm[pr][0].min(), pm[pr][1].min())) + P_inc(P, pr, a0) for pr in all_pairs}
    S = set(sorted(all_pairs, key=lambda pr: -sig[pr])[:init_pairs])
    lb, best, best_c, optimal = 0., np.array(a0), inc, False
    for rnd in range(rounds):
        m = cp_model.CpModel()
        x = {(i, c): m.NewBoolVar(f"x{i}_{c}") for i in range(NL) for c in A[i]}
        for i in range(NL):
            m.AddExactlyOne(x[i, c] for c in A[i])
        for c in set().union(*[set(a) for a in A]):
            m.AddAtMostOne(x[i, c] for i in range(NL) if (i, c) in x)
        obj = []
        U2 = {i: P.U[i, A[i]].copy() for i in range(NL)}
        nf = 0
        for (i, j), (mi, mj, M) in pm.items():
            forb = (M > inc + 1e-9)
            for a_, b_ in zip(*np.nonzero(forb)):
                m.AddBoolOr([x[i, A[i][a_]].Not(), x[j, A[j][b_]].Not()])
                nf += 1
            if (i, j) in S:
                y = {}
                for a_ in range(len(A[i])):
                    ys = []
                    for b_ in range(len(A[j])):
                        if forb[a_, b_] or A[i][a_] == A[j][b_]:
                            continue
                        v = m.NewBoolVar("")
                        y[a_, b_] = v
                        ys.append(v)
                        obj.append((int(round(M[a_, b_] * scale)), v))
                    m.Add(sum(ys) == x[i, A[i][a_]]) if ys else m.Add(x[i, A[i][a_]] == 0)
                for b_ in range(len(A[j])):
                    ys = [y[a_, b_] for a_ in range(len(A[i])) if (a_, b_) in y]
                    m.Add(sum(ys) == x[j, A[j][b_]]) if ys else m.Add(x[j, A[j][b_]] == 0)
            else:
                U2[i] = U2[i] + .5 * mi
                U2[j] = U2[j] + .5 * mj
        for i in range(NL):
            for k, c in enumerate(A[i]):
                obj.append((int(round(U2[i][k] * scale)), x[i, c]))
        m.Minimize(sum(co * v for co, v in obj))
        for i in range(NL):                              # hint: the incumbent
            for c in A[i]:
                m.AddHint(x[i, c], int(best[i] == c))
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = time_limit
        s.parameters.num_workers = workers
        t0 = time.time()
        st = s.Solve(m)
        lb = max(lb, s.BestObjectiveBound() / scale)
        optimal = st == cp_model.OPTIMAL
        a = np.array([next((c for c in A[i] if s.Value(x[i, c])), -1) for i in range(NL)]) \
            if st in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None
        full = P.cost(a) if a is not None else np.inf
        if a is not None and full < best_c - 1e-12:
            best, best_c = a, full
        if verbose:
            print(f"  CP-SAT round {rnd}: |S| {len(S)} of {len(all_pairs)} pairs, {nf} forbidden pairs, "
                  f"status {s.StatusName(st)} in {time.time() - t0:.0f} s, model bound {s.BestObjectiveBound() / scale:.6f}"
                  f", model value {s.ObjectiveValue() / scale if a is not None else float('nan'):.6f}, "
                  f"its full cost {full:.6f}, incumbent {best_c:.6f}, certified gap {(best_c - lb):.6f}", flush=True)
        if best_c - lb < 1e-6 or a is None:
            break
        # grow S by the pairs whose omitted terms are largest at the model's solution
        omitted = sorted((pr for pr in all_pairs if pr not in S), key=lambda pr: -P_inc(P, pr, a))
        if not omitted:
            break
        S |= set(omitted[:add_pairs])
    return lb, best, best_c, optimal


def P_inc(P, pr, a):
    i, j = pr
    return float(P.pair(i, j, [int(a[i])], [int(a[j])])[0, 0])


def restrict(A, LB, inc_a, cap):
    """The cap codewords of each letter with the lowest per-(letter, codeword) bound, plus the incumbent's."""
    out = []
    for i, a in enumerate(A):
        keep = set(a[np.argsort(LB[i])[:cap]].tolist()) | {int(inc_a[i])}
        out.append(np.array(sorted(keep)))
    return out


def certify(T, U, allowed, inc_a, verbose=True, time_limit=300, workers=2, dom_cap=40, init_pairs=12):
    P = Problem(T, U, allowed)
    inc = P.cost(np.asarray(inc_a))
    if verbose:
        print(f"CERTIFY: {P.NL} letters, domains " + " ".join(str(len(a)) for a in P.A) + f"; incumbent {inc:.6f}",
              flush=True)
    A, branch, LB = dominance(P, inc, verbose=verbose)
    res = {"incumbent": inc, "branching_bound": branch, "domains": [len(a) for a in A]}
    if max(len(a) for a in A) > dom_cap:
        print(f"CERTIFY (fallback: dominance pruning left domains up to {max(len(a) for a in A)} codewords, too many for "
              f"the exact model): restricted to the {dom_cap} lowest-bound codewords per letter + the incumbent's; the "
              f"model's bound below is for the RESTRICTED problem and is NOT a certificate of the full one", flush=True)
        A = restrict(A, LB, inc_a, dom_cap)
        res["restricted_to"] = dom_cap
    lb, best, best_c, optimal = sparsified(P, A, inc, inc_a, time_limit=time_limit, workers=workers, verbose=verbose,
                                           init_pairs=init_pairs)
    certified = res.get("restricted_to") is None
    res.update({"lower_bound": max(lb, branch) if certified else branch, "restricted_bound": None if certified else lb,
                "best": [int(c) for c in best], "best_cost": best_c, "optimal_last_round": optimal})
    res["gap"] = best_c - res["lower_bound"]
    if verbose:
        print(f"CERTIFY: incumbent {inc:.6f} -> {best_c:.6f}; lower bound {res['lower_bound']:.6f} "
              f"(branching {branch:.6f}, sparsified model {lb:.6f}); certified gap {res['gap']:.6f} "
              f"({res['gap'] / max(best_c, 1e-12):.1%})", flush=True)
    return res
