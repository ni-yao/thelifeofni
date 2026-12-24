"""How many eval cases does it take to catch a regression?

The current version passes 85% of cases. Churn is the share of cases that flip
between two runs of the same version. With one run per case the detection rates
are exact; with several they come from calling gate() on simulated evals.
Run: python3 eval_power.py   (Python 3.10+, standard library, about 15 seconds)
"""
import random
from bisect import bisect_left
from functools import lru_cache
from math import comb, exp, lgamma, log, sqrt
from statistics import fmean, stdev

PASS_RATE, CHURN = 0.85, (0.02, 0.10, 0.20)


def p_value(worse, better):
    """Chance of a split at least this bad if the change did nothing."""
    changed = worse + better
    return sum(comb(changed, k) for k in range(worse, changed + 1)) / 2**changed


def gate(current, new, must_pass=()):
    """Paired z-test. Each score is the share of runs that one case passed."""
    if any(score < 1 for score in must_pass):
        return "block"
    drops = [a - b for a, b in zip(current, new, strict=True)]
    error = stdev(drops) / sqrt(len(drops))
    if fmean(drops) > 1.645 * error:    # 5% of harmless changes land here
        return "block"
    if fmean(drops) > 0.842 * error:    # 20% get at least this far
        return "review"
    return "ship"


@lru_cache(maxsize=None)
def sign_test(changed, alpha=0.05):
    """Fewest worse cases, out of all that changed, with p_value <= alpha."""
    worse, ways = changed, 1
    while ways / 2**changed <= alpha:
        worse -= 1
        ways += comb(changed, worse)
    return worse + 1


def z_test(changed, cases):
    """The same for the first test in gate(), with one run of each version."""
    for worse in range(changed // 2, changed + 1):
        drop = (2 * worse - changed) / cases
        if drop > 1.645 * sqrt((changed / cases - drop**2) / (cases - 1)):
            return worse
    return changed + 1


def binomial(k, n, p):
    return exp(lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)
               + k * log(p) + (n - k) * log(1 - p))


def stopped(cases, worse, better, fewest=sign_test):
    """Chance that a test stops the release, when each case gets worse or
    better with these chances and each version runs once."""
    total = 0
    for changed in range(cases + 1):
        weight = binomial(changed, cases, worse + better)
        if weight > 1e-12:
            total += weight * sum(binomial(k, changed, worse / (worse + better))
                                  for k in range(fewest(changed), changed + 1))
    return total


def flips(drop, churn):
    """Chances that a case gets worse, or better, when a change breaks some
    cases or weakens all of them in proportion."""
    better = (1 - drop / PASS_RATE) * churn / 2 or 1e-12
    return drop + better, better


def cases_needed(drop, churn):
    return 1 + bisect_left(range(1, 4096), 0.80,
                           key=lambda n: stopped(n, *flips(drop, churn)))


def pass_chances(rng, cases, churn):
    """Give each case its own chance of passing (a beta distribution)."""
    share = churn / (2 * PASS_RATE * (1 - PASS_RATE))
    size = share / (1 - share)
    return [rng.betavariate(PASS_RATE * size, (1 - PASS_RATE) * size)
            for _ in range(cases)]


def changes(rng, drop):
    hit = drop / PASS_RATE                              # 1 in 17 for 5 points
    return (lambda p: 0 if rng.random() < hit else p,   # some cases break
            lambda p: p * (1 - hit),                    # all lose the same share
            lambda p: p / (p + (1 - p) * 2.54),         # flaky cases lose most
            lambda p: p)                                # nothing changed


def simulate(cases, runs, churn, drop=0.05, trials=4000):
    """Share of releases stopped, by rule, for each kind of change."""
    rng, count = random.Random(1), [[0] * 4 for _ in range(3)]
    score = lambda p: sum(rng.random() < p for _ in range(runs)) / runs
    for _ in range(trials):
        chance = pass_chances(rng, cases, churn)
        a = [score(p) for p in chance]
        for i, change in enumerate(changes(rng, drop)):
            b = [score(change(p)) for p in chance]
            votes = [round(x) - round(y) for x, y in zip(a, b)]
            count[0][i] += p_value(votes.count(1), votes.count(-1)) <= 0.05
            count[1][i] += gate(a, b) == "block"
            count[2][i] += gate(a, b) != "ship"
    return [[c / trials for c in row] for row in count]


if __name__ == "__main__":
    for split in ((6, 0), (8, 2), (4, 0)):
        print("%d worse, %d better:" % split, f"{p_value(*split):.2%}")
    print("\nCases  Chance of catching a 5-point drop, 1 run, sign test at 5%")
    print("         churn 2%  churn 10%  churn 20%")
    for n in (50, 100, 150, 200, 300, 400, 500, 600, 800, 1000):
        print(f"{n:5}", *(f"{stopped(n, *flips(0.05, c)):10.0%}" for c in CHURN))
    print("   50", *(f"{stopped(50, *flips(0.05, c), lambda m: z_test(m, 50)):10.0%}"
                     for c in CHURN), "  (z-test instead)")
    print("\nCases needed to catch a drop 80% of the time (rule of thumb)")
    for d in (0.10, 0.05, 0.02):
        print(f"{d:4.0%}", *(f"{cases_needed(d, c):8,} "
                             f"({6.2 * (d + c) / d**2:,.0f})" for c in CHURN))

    rng = random.Random(1)    # averaged over 200,000 cases, near enough exact
    pairs = [(p, changes(rng, 0.05)[2](p)) for p in pass_chances(rng, 200_000, 0.10)]
    flaky = fmean(p * (1 - q) for p, q in pairs), fmean((1 - p) * q for p, q in pairs)
    once = lambda n, alpha: [stopped(n, *chances, lambda m: sign_test(m, alpha))
                             for chances in (flips(0.05, 0.10), flips(0.05, 0.10),
                                             flaky, flips(0, 0.10))]
    vote, block, review = simulate(200, 3, 0.10)
    print("\nShare of releases stopped           1 case in  all lose  flaky lose  nothing")
    print("(85% pass rate, 10% churn)          17 breaks  6% each   the most    changed")
    for label, row in (("200 cases, 1 run, sign test at 5%", once(200, 0.05)),
                       ("200 cases, 1 run, sign test at 20%", once(200, 0.20)),
                       ("200 cases, 1 run, any drop", once(200, 0.50)),
                       ("200 cases, 3 runs, majority at 5%", vote),
                       ("200 cases, 3 runs, averaged at 5%", block),
                       ("200 cases, 3 runs, averaged at 20%", review),
                       ("600 cases, 1 run, sign test at 5%", once(600, 0.05))):
        print(f"{label:35}" + "".join(f"{v:10.0%}" for v in row))
    print(f"\n50 must-pass cases at 99% each block {1-.99**50:.0%} of releases")
    least = next(d for d in range(1, 85)
                 if stopped(50, *flips(d / 100, 0.10)) >= 0.8)
    print(f"50 cases, 10% churn, 1 run: catch a {least}-point drop 80% of the time")
    print("50 cases, 10% churn, 3 runs averaged: catch a 12-point drop "
          f"{simulate(50, 3, 0.10, drop=0.12)[1][0]:.0%} of the time")
    for new in (0.80, 0.83):
        spread = PASS_RATE * (1 - PASS_RATE) + new * (1 - new)
        n = 6.2 * spread / (PASS_RATE - new)**2
        print(f"Canary, 85% to {new:.0%}: {n:,.0f} graded requests per version")
