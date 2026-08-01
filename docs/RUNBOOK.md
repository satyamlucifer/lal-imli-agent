# Runbook

## Demo-day steps

1. `make setup` — fresh venv, deps synced, `.env` present, preflight green.
2. Confirm `.env` has real `CLICKHOUSE_*`, `ANTHROPIC_API_KEY`, `LANGFUSE_*`
   filled in (not the placeholders from `.env.example`).
3. `make load` — check the printed `load.sh` command, then run it against your
   ClickHouse Cloud service to load the 8 base tables.
4. `make run SPEC=01_express_checkout` — walk through the gate interactively
   in `make ui` if the UI is wired by then; otherwise `AUTO=1`.
5. Repeat for `02_group_family`, `04_abandoned_checkout_recovery`,
   `05_instant_forex` — zero code changes expected by H+12 (see the
   merge-point schedule in `README.md`).
6. At H+16: the `03_status_sharing` hold-out rehearsal — see
   `evals/holdout/README.md`. Record what broke here, below.
7. At the announced unseen-spec release time: `make run SPEC=<sixth_spec>
   AUTO=1`, then walk the trace end to end before submitting. **No trace, no
   credit** — screenshot or link the Langfuse trace URL from
   `out/<spec>/<run>/trace_url.txt`.
8. `make ui` — walk the judges through Schema / Insights / Context diff /
   Gate for at least one known spec and the sixth spec.

## Panic button

If something breaks live, in order of preference:

1. **Re-run with `AUTO=1`.** Most demo-day failures are gate-related (Owner
   D's real blocking UI not finished) — the stub in
   `ui/components/gate.py` always auto-approves, so `AUTO=1` sidesteps a
   half-built interactive gate without touching the trace shape.
2. **Fall back to a previous spec's `out/` directory** if the live run
   against your ClickHouse Cloud service fails (network blip, quota). The UI
   reads whatever's on disk — a stale-but-real run beats a crashed live demo.
3. **If ClickHouse is unreachable:** `ch.py`'s client construction is wrapped
   — it falls back to an in-memory stub client rather than raising, so
   `make run` still produces `out/` artifacts (with `bytes_read=None` and
   empty query results) even fully offline. Say so explicitly to judges
   rather than presenting stub numbers as live.
4. **If Langfuse is unreachable:** `tracing.py` no-ops instead of raising;
   `trace_url.txt` will be empty. Have a screenshot of an earlier successful
   trace ready as backup evidence for "no trace, no credit."
5. **Never edit `pipeline.py` live on demo day.** If the orchestration itself
   is broken, that's a `docs/CONTRACTS.md`-tier fix, not a live patch —
   revert to the last known-good commit instead.

## Rehearsal log (fill in after H+16)

- What broke on `03_status_sharing` with zero code changes:
- What we fixed vs. what we're accepting as a known gap:
- Whether the fix generalizes to "any spec with a nonstandard envelope" or
  was specific to this one:
