"""What client retries do to an LLM API that loses half its capacity.

A provider runs 100 calls at once and queues the rest. From minute 5 to
minute 10 it has only 50 slots. A client that has waited too long hangs up and
may retry. Four retry policies meet six sets of conditions.

Run it with: python3 retry_budget_sim.py    (standard library, seeded)
"""
import heapq
import itertools
import random
from types import SimpleNamespace as User

RATE, SLOTS, LOST = 8.0, 100, 50   # users per second, calls at once, slots lost
WORK, GLITCH = (5.0, 15.0), 0.02   # seconds per call, share that fail at random
OUTAGE, BACK, END = 300, 600, 3600  # seconds: slots lost, slots back, last user
SDK = [0.5, 1]                     # pauses before an SDK's two retries (s)
APP = SDK + [2] + SDK + [4] + SDK  # an application loop: three SDK calls
JOB = APP + [30] + APP + [60] + APP  # a job queue: three runs of that loop


class RetryBudget:
    """Each user request earns one token. Each retry costs ten.

    Add a lock before you share one budget between threads.
    """

    def __init__(self, requests_per_retry=10, burst=10):
        self.cost = requests_per_retry
        self.tokens = self.limit = burst * self.cost

    def on_request(self):
        self.tokens = min(self.limit, self.tokens + 1)

    def allow_retry(self):
        if self.tokens < self.cost:
            return False           # over budget: fail or requeue
        self.tokens -= self.cost
        return True


POLICIES = {"1 attempt": ([], False), "3 attempts": (SDK, False),
            "3 x 3 x 3": (JOB, False), "3 + budget": (SDK, True)}
CONDITIONS = {
    "A. Long queue": {},
    "B. A, hang-ups stop the call": {"hangup_stops": True},
    "C. A, clients wait 60 s": {"timeout": 60},
    "D. A, timeouts not retried": {"retry_timeouts": False},
    "E. Short queue, free rejections": {"queue_max": 50},
    "F. E, a rejection costs 5%": {"queue_max": 50, "reject_cost": 0.5},
}


def simulate(pauses, budgeted, rate=RATE, queue_max=300, timeout=30,
             hangup_stops=False, retry_timeouts=True, reject_cost=0.0, seed=1):
    rng, order, budget = random.Random(seed), itertools.count(), RetryBudget()
    minutes, load, events = [[] for _ in range(60)], [0] * 240, []
    slots, leaves_queue, debt = [0.0] * SLOTS, [], 0.0  # slots: when each frees

    def schedule(time, event, user=None):
        heapq.heappush(events, (time, next(order), event, user))

    schedule(OUTAGE, "outage")
    now = rng.expovariate(rate)
    while now < END:
        user = User(work=rng.uniform(*WORK), attempts=0, answered=False)
        minutes[int(now // 60)].append(user)
        schedule(now, "send", user)
        now += rng.expovariate(rate)

    while events:
        now, _, event, user = heapq.heappop(events)
        if event == "outage":      # the first slots to fall free are lost
            slots = sorted(slots)[LOST:] + [BACK] * LOST
            continue
        if event == "failed":
            retry = user.attempts - 1
            if retry < len(pauses) and (not budgeted or budget.allow_retry()):
                pause = pauses[retry] * rng.uniform(0.75, 1)
                schedule(now + pause, "send", user)
            continue
        if user.attempts == 0:
            budget.on_request()
        user.attempts += 1
        load[int(now // 60)] += 1
        while leaves_queue and leaves_queue[0] <= now:
            heapq.heappop(leaves_queue)
        if len(leaves_queue) >= queue_max:
            debt += reject_cost    # paid by the next call that is accepted
            schedule(now, "failed", user)
            continue
        # First in, first out: a call's start and end are known on arrival.
        free, hang_up = heapq.heappop(slots), now + timeout
        start = max(free, now)
        done, debt = start + user.work + debt, 0.0
        released = min(done, hang_up) if hangup_stops else done
        heapq.heappush(slots, max(free, released))
        heapq.heappush(leaves_queue, min(start, released))
        if done > hang_up:
            if retry_timeouts:
                schedule(hang_up, "failed", user)
        elif rng.random() < GLITCH:
            schedule(done, "failed", user)
        else:
            user.answered = True
    return load, minutes


def share(minutes):
    users = sum(minutes, [])
    return sum(user.answered for user in users) / len(users)


def measure(load, minutes):
    peak = max(sum(load[m:m + 5]) for m in range(56)) / 300 / RATE
    bad = [m for m in range(10, 60) if share(minutes[m:m + 1]) < 0.95]
    recovery = "never" if 59 in bad else max(bad, default=9) - 9
    return f"{peak:.1f}x", f"{share(minutes[5:20]):.0%}", recovery


def row(label, cells):
    print(f"{label:32}" + "".join(f"{cell:>12}" for cell in cells))


def main():
    runs = {name: [simulate(*p, **condition) for p in POLICIES.values()]
            for name, condition in CONDITIONS.items()}
    results = {name: [measure(*run) for run in runs[name]] for name in runs}
    first = [minutes for _, minutes in runs["A. Long queue"]]
    row("", POLICIES)
    row("Answered before the outage", [f"{share(m[:5]):.1%}" for m in first])
    for i, title in enumerate([
            "Load in the busiest 5 minutes, as a multiple of normal",
            "Users answered, from the start of the outage to 10 minutes after",
            "Minutes from capacity's return until 95% are answered again"]):
        print(f"\n{title}")
        for name, cells in results.items():
            row(name, [cell[i] for cell in cells])
    print("\nThe same, with one number in the script changed")
    for name, cost in {"F, a rejection costs 2%": 0.2,
                       "F, a rejection costs 50%": 5.0}.items():
        row(name, [measure(*simulate(*p, queue_max=50, reject_cost=cost))[2]
                   for p in POLICIES.values()])
    print("\nCondition A: users answered, by minute of arrival")
    for i in range(30):
        row(f"{i}", [f"{share(m[i:i + 1]):.0%}" for m in first])
    print("\nCondition A with the budget, 40 runs with different random seeds")
    for load, rate in {"80%": 8.0, "90%": 9.0, "95%": 9.5}.items():
        ends = [measure(*simulate(*POLICIES["3 + budget"], rate=rate, seed=s))
                for s in range(1, 41)]
        recovered = sum(recovery != "never" for _, _, recovery in ends)
        print(f"Load at {load} of capacity: {recovered} recover by minute 60")


if __name__ == "__main__":
    main()
