"""SLO arithmetic for an LLM feature, and how soon a sampled score shows a drop.

The inputs are made up: a support assistant with 1,000 responses an hour, 6% of
them bad on a normal day, and a 90% quality target. Edit the constants to fit.
Run: python3 sampled_slo.py     (standard library only, about 10 seconds)
"""
import random
from functools import lru_cache
from itertools import accumulate
from math import exp, lgamma, log

MONTH = 720                       # hours in a 30-day SLO window
TRAFFIC = 1000                    # responses an hour
BUDGET = 0.10                     # share of bad responses a 90% target allows
NORMAL = 0.06                     # share of bad responses on a normal day
DROPS = (0.05, 0.10, 0.20, 0.40)  # share of responses that a change turns bad
PERFECT = (1.00, 0.00)            # a judge: share of bad responses it catches,
FLAWED = (0.80, 0.05)             # and share of good ones it wrongly flags
WARMUP, HORIZON, RUNS = 120, 240, 2000  # hours before, hours after, repeats

PAGES = """
           bad   max bad share for  wait for a page if this share fails
target allowed  burn  14.4x     6x     5%    10%    20%    40%  100%"""
TICKETS = """
judged  ticket when          false    hours to see a drop (p50/p90) of
/hour   this many bad      tickets    5 pts    10 pts   20 pts   40 pts"""


def first_page(budget, broken):
    """Wait for a page from the SRE Workbook's rules once a share `broken` of
    responses fails: the window's average must climb to burn rate * budget."""
    wait = min((span * burn * budget / broken for span, burn in
                ((1, 14.4), (6, 6)) if burn * budget <= broken), default=None)
    if wait is None:
        return "never"
    return f"{wait:.1f} h" if wait > 1 else f"{wait * 60:.0f} min"


def reported(p, judge):
    """Share of responses that the judge calls bad when a share p really is."""
    catches, flags = judge
    return p * catches + (1 - p) * flags


@lru_cache
def odds(n, p):
    """Cumulative chance of 0..n bad verdicts among n when a share p is bad."""
    return list(accumulate(
        exp(lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)
            + k * log(p) + (n - k) * log(1 - p)) for k in range(n + 1)))


def cusum(bad, n, worse=NORMAL + 0.10, stop=8):
    """Running score, never below 0: up per bad verdict, down per good one. At
    `stop` = 8 it is about as quiet as the 24-hour window."""
    up, down = log(worse / NORMAL), log((1 - NORMAL) / (1 - worse))
    score = accumulate(bad, lambda s, b: max(0, s + up * b - down * (n - b)),
                       initial=0)
    return [s >= stop for s in score][WARMUP + 1:]


def window(bad, hours, limit):
    """For each hour after the warm-up: did the last `hours` hours
    bring in `limit` or more bad verdicts?"""
    total = [0, *accumulate(bad)]
    return [total[t] - total[t - hours] >= limit
            for t in range(WARMUP + 1, len(total))]


def simulate(n, label, rule, judge=PERFECT):
    """Judge n responses an hour. Print the share of normal months with
    a false ticket, then the hours to see each drop (p50/p90)."""
    rng = random.Random(2026)

    def verdicts(p, hours):  # number of bad verdicts in each hour
        return rng.choices(range(n + 1), k=hours,
                           cum_weights=odds(n, reported(p, judge)))

    false = sum(any(rule(verdicts(NORMAL, WARMUP + MONTH)))
                for _ in range(RUNS)) / RUNS
    row = f"{n:>5}   {label:<22}{false:>4.0%} "
    for drop in DROPS:
        waits = []
        for _ in range(RUNS):
            alerts = rule(verdicts(NORMAL, WARMUP)
                          + verdicts(NORMAL + drop, HORIZON))
            waits.append((alerts + [True]).index(True) + 1)
        waits.sort()
        row += f"{waits[RUNS // 2]:>5}/{waits[RUNS * 9 // 10]:<3}"
    print(row.rstrip())


def main():
    print(f"{TRAFFIC:,} responses an hour, {TRAFFIC * MONTH:,} in 30 days")
    print(PAGES)
    for target in (0.999, 0.995, 0.99, 0.95, 0.90):
        b = 1 - target
        cells = [f"{x * b:.1%}" if x * b < 1 else "never" for x in (14.4, 6)]
        cells += [first_page(b, share) for share in (*DROPS, 1)]
        print(f"{target:6.1%}{b * TRAFFIC * MONTH:>8,.0f}{1 / b:>5.0f}x"
              + "".join(f"{cell:>7}" for cell in cells))

    print("\nverdicts needed to put the limit 4 standard errors above normal")
    for normal, judge in ((NORMAL, PERFECT), (0.08, PERFECT), (NORMAL, FLAWED)):
        p, limit = reported(normal, judge), reported(BUDGET, judge)
        print(f"normal {p:.1%}, limit {limit:.1%}: "
              f"{16 * p * (1 - p) / (limit - p) ** 2:,.0f}")

    print(TICKETS)
    print(f"        {'burn rate after the drop':<26}" + "".join(
        f"{(NORMAL + drop) / BUDGET:>8.1f}x" for drop in DROPS))
    for n, hours, judge in ((5, 24, PERFECT), (5, 120, PERFECT),
                            (25, 72, PERFECT), (25, 24, PERFECT),
                            (100, 6, PERFECT), (600, 1, PERFECT),
                            (25, 24, FLAWED), (65, 24, FLAWED)):
        limit = round(reported(BUDGET, judge) * n * hours)
        label = f"{limit} of {n * hours:,} in {hours} h"
        simulate(n, label + " *" * (judge is FLAWED),
                 lambda bad: window(bad, hours, limit), judge)
    simulate(25, "60 in 24 h, 15 in 6 h", lambda bad: [
        slow and fast for slow, fast in zip(window(bad, 24, 60),
                                            window(bad, 6, 15))])
    simulate(25, "15 of 75 in 3 h", lambda bad: window(bad, 3, 15))
    simulate(25, "running score (CUSUM)", lambda bad: cusum(bad, 25))
    print(f"* a judge that catches {FLAWED[0]:.0%} of bad responses, "
          f"flags {FLAWED[1]:.0%} of good ones")
    print("  The same rule if it really flags 6%:")
    simulate(65, "195 of 1,560 in 24 h *", lambda bad: window(bad, 24, 195),
             (0.80, 0.06))


if __name__ == "__main__":
    main()
