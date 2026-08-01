# How to propose a contract change

`src/lal_imli/contracts.py` (and `pipeline.py`, which is written against it) are
the only files every owner depends on simultaneously. A bad edit there breaks
all four packages at once, which is exactly what we can't afford mid-24h-build.

## The process

1. **Announce.** Post in the team channel: which model, which field, add vs.
   rename vs. remove, and why. Include the actual diff if you can.
2. **Get all four acks.** Not majority — all four. If someone's asleep/heads
   down, wait or find the change that doesn't need their input.
3. **One commit, touching only `contracts.py`** (plus `tests/test_contracts.py`
   if you're adding round-trip coverage for a new model). Don't bundle a
   contract change with unrelated package work — it makes the diff harder to
   review under time pressure and harder to revert if it breaks someone.
4. **Everyone rebases immediately** after that commit lands. Don't let it sit
   ahead of you for more than a few minutes — a stale contracts.py is how two
   people build against two different shapes of the same model without
   noticing until integration.

## What's free vs. what's not

- **Free (no ack needed, still announce as a courtesy):** adding a new
  `Optional`/defaulted field to an existing model. Existing callers keep
  working unchanged.
- **Not free (needs the full process above):** renaming a field, removing a
  field, narrowing a type (e.g. `str` -> `Literal[...]`), or changing a
  field's semantics without changing its name. Any of these breaks whoever
  else is holding that model right now.
- **Also not free:** changing `pipeline.py`'s orchestration order or the
  functions it calls from each package. It's frozen for a reason — every
  owner is building against the exact call sequence it already runs. If the
  sequence genuinely needs to change (e.g. a step needs to move before
  another), that's a contract-tier proposal too.

## Adding a brand-new contract (not editing an existing one)

Lower bar, but still: announce it, get a quick ack (not a blocking one — new
additive types are unlikely to break anyone), add it to `contracts.py`, and add
a round-trip test in `tests/test_contracts.py`.
