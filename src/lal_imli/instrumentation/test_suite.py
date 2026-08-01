"""Turn PM questions from spec.md into deterministic SQL checks."""

from __future__ import annotations

from pathlib import Path

from lal_imli.contracts import QuestionTest, SpecBundle
from lal_imli.tracing import traced


def _extract_questions(spec: SpecBundle) -> list[str]:
    lines = Path(spec.spec_md_path).read_text().splitlines()
    questions: list[str] = []
    capture = False
    for line in lines:
        stripped = line.strip()
        if stripped == "## Questions the PM will ask":
            capture = True
            continue
        if capture and stripped.startswith("## "):
            break
        if capture and stripped.startswith("- "):
            questions.append(stripped[2:].strip())
    return questions


def _compile_sql(spec: SpecBundle, question: str, table: str) -> str:
    q = question.lower()

    if "conversion vs standard checkout" in q:
        return (
            f"SELECT event_type, uniqExact(application_id) AS applications "
            f"FROM {table} "
            "WHERE event_type IN ('express_checkout_shown', 'express_payment_confirmed') "
            "GROUP BY event_type ORDER BY event_type"
        )
    if "otp / payment fails" in q or "otp_success" in q:
        return (
            f"SELECT device_type, os, geoip_country_code, avg(otp_success) AS otp_success_rate "
            f"FROM {table} WHERE event_type = 'otp_entered' "
            "GROUP BY device_type, os, geoip_country_code ORDER BY otp_success_rate ASC"
        )
    if "faster is express" in q or "latency_ms" in q:
        return (
            f"SELECT quantile(0.5)(payment_latency_ms) AS p50_latency_ms, "
            f"avg(dateDiff('second', shown_ts, confirmed_ts)) AS avg_time_to_confirm_s "
            f"FROM ("
            f"SELECT application_id, "
            f"minIf(timestamp, event_type = 'express_checkout_shown') AS shown_ts, "
            f"minIf(timestamp, event_type = 'express_payment_confirmed') AS confirmed_ts, "
            f"max(payment_latency_ms) AS payment_latency_ms "
            f"FROM {table} GROUP BY application_id)"
        )
    if "adopt express" in q or "saved-method type" in q:
        return (
            f"SELECT device_type, geoip_country_code, saved_method_type, "
            f"uniqExactIf(application_id, event_type = 'express_checkout_shown') AS shown_apps, "
            f"uniqExactIf(application_id, event_type = 'express_checkout_selected') AS selected_apps "
            f"FROM {table} GROUP BY device_type, geoip_country_code, saved_method_type "
            "ORDER BY selected_apps DESC"
        )

    if "completion rate" in q and "group size" in q:
        return (
            f"SELECT group_size, "
            f"uniqExactIf(group_id, event_type = 'group_started') AS started_groups, "
            f"uniqExactIf(group_id, event_type = 'group_submitted') AS submitted_groups "
            f"FROM {table} GROUP BY group_size ORDER BY group_size"
        )
    if "added vs removed" in q or "churn" in q:
        return (
            f"SELECT group_id, countIf(event_type = 'traveller_added') AS added_cnt, "
            f"countIf(event_type = 'traveller_removed') AS removed_cnt "
            f"FROM {table} GROUP BY group_id ORDER BY removed_cnt DESC, added_cnt DESC"
        )
    if "docs_complete" in q or "document completion" in q:
        return (
            f"SELECT group_size, avg(docs_complete) AS docs_complete_rate "
            f"FROM {table} WHERE event_type = 'traveller_added' "
            "GROUP BY group_size ORDER BY group_size"
        )
    if "destinations / segments drive group applications" in q or "drive group applications" in q:
        return (
            f"SELECT destination, device_type, geoip_country_code, "
            f"uniqExactIf(group_id, event_type = 'group_started') AS groups_started "
            f"FROM {table} GROUP BY destination, device_type, geoip_country_code "
            "ORDER BY groups_started DESC"
        )

    if "reconversion" in q or "recoverable" in q:
        return (
            f"SELECT drop_step, "
            f"uniqExactIf(application_id, event_type = 'abandonment_detected') AS abandoned_apps, "
            f"uniqExactIf(application_id, event_type = 'reconverted') AS recovered_apps "
            f"FROM {table} GROUP BY drop_step ORDER BY recovered_apps DESC"
        )
    if "channel recovers best" in q or "open → click → reconvert" in q or "open -> click -> reconvert" in q:
        return (
            f"SELECT channel, "
            f"uniqExactIf(application_id, event_type = 'reminder_sent') AS sent_apps, "
            f"uniqExactIf(application_id, event_type = 'reminder_opened') AS opened_apps, "
            f"uniqExactIf(application_id, event_type = 'reminder_cta_clicked') AS clicked_apps, "
            f"uniqExactIf(application_id, event_type = 'reconverted') AS reconverted_apps "
            f"FROM {table} GROUP BY channel ORDER BY reconverted_apps DESC"
        )
    if "timing" in q or "hours_since_drop" in q or "1h vs 24h vs 48h" in q:
        return (
            f"SELECT multiIf(hours_since_drop <= 1, '1h', hours_since_drop <= 24, '24h', "
            f"hours_since_drop <= 48, '48h', '48h+') AS timing_bucket, "
            f"uniqExactIf(application_id, event_type = 'reminder_sent') AS sent_apps, "
            f"uniqExactIf(application_id, event_type = 'reconverted') AS recovered_apps "
            f"FROM {table} GROUP BY timing_bucket ORDER BY timing_bucket"
        )
    if "segment cuts" in q or "same drop-offs" in q:
        return (
            f"SELECT device_type, geoip_country_code, destination, drop_step, "
            f"uniqExactIf(application_id, event_type = 'reconverted') AS recovered_apps "
            f"FROM {table} GROUP BY device_type, geoip_country_code, destination, drop_step "
            "ORDER BY recovered_apps DESC"
        )

    if "attach rate" in q:
        return (
            f"SELECT destination, "
            f"uniqExactIf(application_id, event_type = 'forex_offer_shown') AS offered_apps, "
            f"uniqExactIf(application_id, event_type = 'forex_purchased') AS purchased_apps "
            f"FROM {table} GROUP BY destination ORDER BY purchased_apps DESC"
        )
    if "aov uplift" in q or "addon_value_inr" in q:
        return (
            f"SELECT quantile(0.5)(addon_value_inr) AS p50_addon_value_inr, "
            f"avg(addon_value_inr) AS avg_addon_value_inr "
            f"FROM {table} WHERE event_type = 'forex_purchased'"
        )
    if "where is the drop" in q:
        return (
            f"SELECT event_type, uniqExact(application_id) AS applications "
            f"FROM {table} WHERE event_type IN "
            "('forex_offer_shown', 'amount_entered', 'forex_added_to_cart', 'forex_purchased') "
            "GROUP BY event_type ORDER BY applications DESC"
        )
    if "currencies attach best" in q or "segment (device/geo) skew" in q:
        return (
            f"SELECT destination, to_currency, device_type, geoip_country_code, "
            f"uniqExactIf(application_id, event_type = 'forex_purchased') AS purchased_apps "
            f"FROM {table} GROUP BY destination, to_currency, device_type, geoip_country_code "
            "ORDER BY purchased_apps DESC"
        )

    if "share rate" in q or "status_shared" in q:
        return (
            f"SELECT status_shared, uniqExactIf(share_id, event_type = 'share_clicked') AS shares "
            f"FROM {table} GROUP BY status_shared ORDER BY shares DESC"
        )
    if "channel mix" in q or "new-user" in q:
        return (
            f"SELECT channel, avg(recipient_is_new_user) AS new_user_open_rate "
            f"FROM {table} WHERE event_type = 'link_opened' GROUP BY channel ORDER BY new_user_open_rate DESC"
        )
    if "k-factor" in q or "recipient_cta_clicked" in q:
        return (
            f"SELECT uniqExactIf(share_id, event_type = 'link_opened' AND recipient_is_new_user = 1) AS new_user_opens, "
            f"uniqExactIf(share_id, event_type = 'recipient_cta_clicked') AS cta_clicks "
            f"FROM {table}"
        )
    if "spread most" in q:
        return (
            f"SELECT destination, uniqExactIf(share_id, event_type = 'link_generated') AS links_generated "
            f"FROM {table} GROUP BY destination ORDER BY links_generated DESC"
        )

    return f"SELECT event_type, count() AS rows FROM {table} GROUP BY event_type ORDER BY rows DESC"


@traced("instrumentation.build_tests", kind="tool")
def build_tests(spec: SpecBundle, staging_table: str = "{table}") -> list[QuestionTest]:
    """Parse PM questions from the spec and compile deterministic SQL checks."""
    questions = _extract_questions(spec)
    if not questions:
        questions = [f"How many raw events were instrumented for {spec.feature_name}?"]
    return [
        QuestionTest(question=question, source="spec", sql=_compile_sql(spec, question, staging_table))
        for question in questions
    ]
