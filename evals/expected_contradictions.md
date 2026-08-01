# Expected contradictions — Context Agent eval set (C1–C9)

> **This is an eval target for grading the Context Agent, never an input to
> it.** Nothing in `src/` may import or reference this file, string-match
> against it, or otherwise let the Context Agent "know the answers." If you
> find yourself tempted to have `context_agent.py` read this file to boost its
> contradiction-detection score, stop — that defeats the entire point of the
> hold-out evaluation. Use this file only to grade what the agent found on its
> own, after the fact.

## Known base-context defects (partial list — extend as you find more)

These are real conflicts/gaps found by reading `base_context.md` closely.
Owner A's real `context_agent.diff_context()` should be able to surface these
(or the equivalent class of issue on the sealed spec) from the data itself,
not from this list.

- **C1 — `visa_issuance_eta_days` doesn't exist where claimed.** Section 2
  ("Application") says `application_started` carries `visa_issuance_eta_days`.
  Section 4's own on-time-delivery definition says that ETA is "reported by
  the fulfilment team from post-purchase systems; not computable from the
  funnel tables here." These two claims contradict each other about whether
  the column is queryable from the funnel tables at all. (This is the
  contradiction the `context_agent.py` STUB fixture already reproduces —
  replace the stub with a real `DESCRIBE TABLE` check.)

- **C2 — Two conflicting conversion-rate definitions.** Section 4 defines
  "Conversion rate" as `completed purchases / sessions` (the headline metric),
  then two paragraphs later defines funnel conversion as `purchase_completed
  users / application_started users` — a materially different denominator.
  Both are called "conversion" with no disambiguating qualifier in most
  dashboards; the Context Agent should flag that any insight using the bare
  word "conversion" needs to specify which one.

- **C3 — `device_type` casing is inconsistent across the raw envelope.**
  Real event samples show mixed casing (`ios` vs `iOS`, `android` vs
  `Android`) split across `device_type` and `os` — two different columns,
  neither of which is a clean single source of truth for platform. Section 6's
  segment-cut guidance ("device_type / os") doesn't warn about this, and a
  naive `GROUP BY device_type` will double-count iOS.

- **C4 — "Session" is used but never defined precisely.** Conversion rate's
  denominator is "sessions," but no table or column in section 3 or 6 is
  identified as the session grain — there's an `app_session_id` in
  `instrumentation_notes.md`-adjacent data, but base_context.md itself never
  names it. An agent computing conversion rate has to guess.

- **C5 — K5 (WhatsApp nudge) and K7 (App 7.45 rollout) overlap in time**
  without the context layer calling out the overlap. Any funnel-timing
  anomaly in Feb–onward data could be attributed to either K5 or K7; the
  context layer doesn't help disambiguate.

- **C6 — Known-issues log has no severity or "still active" status.** K1–K7
  are listed flat, with no indication of which are resolved vs. ongoing as of
  the spec dataset's date range — a stale entry could mislead an insight into
  blaming a fixed bug.

- **C7 — `citizenship` is listed as a segment cut (section 6) but never
  defined as an entity or column** in section 2's entity list or section 3's
  table schema — it's mentioned exactly once.

- **C8 — Passport-capture pass rate's threshold flag name
  (`is_crossed_failed_attempt_threshold`) is double-negative and easy to get
  backwards** — the metric formula in section 4 gets the polarity right, but
  nothing flags this as an error-prone column for a schema designer building
  a downstream capture-quality metric to invert.

- **C9 — Region groupings (GCC, SEA, Schengen, Americas, ...) are named in
  section 2 but never enumerated** — there's no canonical destination-to-region
  mapping anywhere in base_context.md, so any "cut by region" analysis has to
  invent one.
