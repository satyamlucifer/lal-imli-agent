-- Express OTP cohort joined to standard purchase baseline (spec 01 cross-table).
-- Placeholders filled by planner; kept here per "one query = one file" rule.
SELECT
    e.device_type AS segment,
    avg(e.otp_success) AS rate,
    count() AS n,
    toUInt64(sum(e.otp_success)) AS successes
FROM {feature_table} AS e
LEFT JOIN {prod_db}.purchase_completed AS p ON e.application_id = p.application_id
LEFT JOIN {prod_db}.pay_now_clicked AS pn ON e.application_id = pn.application_id
WHERE e.event_type = 'otp_entered'
GROUP BY e.device_type
