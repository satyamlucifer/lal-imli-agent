# Hold-out spec — DO NOT OPEN

> **`Atlys/specs/03_status_sharing/` is sealed. Do not open `spec.md` or
> `events.ndjson` until the rehearsal at H+16.** It is our proxy for the unseen
> sixth spec: 40% of its rows lack the standard envelope, and it introduces a
> cross-actor join key. If our pipeline handles it cold, it will handle the
> sealed spec. **Build for the unseen spec, not the five you know.**
>
> **Custody: Owner D.** If you have already read it, say so now — we'll pick a
> different hold-out.

## Why this exists

The Click-a-thon's own sixth spec is unseen until the final hours (see
`Atlys/PROBLEM_STATEMENT.md`, "The unseen spec"). Judging weights it heavily —
"systems tuned to the five known specs will show their seams here." We can't
rehearse against the real thing early, so `03_status_sharing` plays that role:
nobody on the team opens it until H+16, and when we do, it's a timed, no-code-
changes rehearsal — exactly the constraint the real sixth spec will impose.

## Rules

1. Nobody opens `Atlys/specs/03_status_sharing/spec.md` or `events.ndjson`
   before H+16, for any reason — not "just to peek at column names," not "just
   the spec, not the events."
2. At H+16: run `make run SPEC=03_status_sharing AUTO=1` with **zero code
   changes** from what's already committed. Whatever breaks is real signal —
   fix it, but note what broke and why in `docs/RUNBOOK.md`'s panic-button
   section, since the same class of failure may hit the real sixth spec.
3. If the rehearsal pipeline can't even locate the spec directory yet (Owner B
   hasn't wired multi-spec profiling), that's fine — it's exactly the kind of
   gap this rehearsal exists to find before the graded run.
4. Owner D holds custody: if anyone else has already opened the sealed spec's
   files (accidentally or otherwise), say so immediately in the team channel so
   we can pick a different hold-out before it stops being useful as a proxy.
