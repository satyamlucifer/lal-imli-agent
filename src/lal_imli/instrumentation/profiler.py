"""JSON path profiler for one spec's raw NDJSON events.

This stays local and deterministic: it reads `events.ndjson`, flattens nested
objects into dotted paths, and emits ClickHouse-flavoured profile hints that the
designer can turn into DDL. The production version should still push the heavy
aggregation into ClickHouse, but this gives the pipeline a real profile today.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from lal_imli.contracts import ColumnProfile, ProfileResult, SpecBundle
from lal_imli.tracing import traced

_HEX32_RE = re.compile(r"^[0-9a-f]{32}$")
_INT8_MAX = 2**8 - 1
_INT16_MAX = 2**16 - 1
_INT32_MAX = 2**32 - 1
_ENVELOPE_FIELDS = [
    "id",
    "timestamp",
    "event",
    "user_id",
    "application_id",
    "device_type",
    "os",
    "app_version",
    "geoip_country_code",
    "destination",
]


def _read_events(path: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def _flatten_json(value: Any, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(value, dict):
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else key
            out.update(_flatten_json(child, child_prefix))
        return out
    if isinstance(value, list):
        out[prefix] = value
        return out
    out[prefix] = value
    return out


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int) and not isinstance(value, bool):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _choose_int_type(max_value: int, min_value: int) -> str:
    if min_value < 0:
        if -2**31 <= min_value <= 2**31 - 1 and -2**31 <= max_value <= 2**31 - 1:
            return "Int32"
        return "Int64"
    if max_value <= _INT8_MAX:
        return "UInt8"
    if max_value <= _INT16_MAX:
        return "UInt16"
    if max_value <= _INT32_MAX:
        return "UInt32"
    return "UInt64"


def _all_hex32(values: list[Any]) -> bool:
    strings = [v for v in values if isinstance(v, str) and v]
    return bool(strings) and len(strings) == len(values) and all(_HEX32_RE.fullmatch(v) for v in strings)


def _is_low_cardinality_string(values: list[str]) -> bool:
    distinct = len(set(values))
    return distinct <= 256 and (distinct <= max(32, len(values) // 2))


def _infer_clickhouse_type(path: str, values: list[Any]) -> str:
    non_null = [v for v in values if v is not None]
    if not non_null:
        return "String"

    kinds = {_type_name(v) for v in non_null}
    if kinds == {"bool"}:
        return "UInt8"
    if kinds <= {"int"}:
        ints = [int(v) for v in non_null]
        return _choose_int_type(max(ints), min(ints))
    if kinds <= {"int", "float"}:
        return "Float64"
    if kinds == {"array"}:
        return "String"
    if kinds == {"string"}:
        strings = [str(v) for v in non_null]
        lowered_path = path.lower()
        if _all_hex32(strings):
            return "FixedString(32)"
        if lowered_path.endswith("currency") and all(len(s) == 3 for s in strings):
            return "LowCardinality(FixedString(3))"
        if lowered_path in {"destination", "geoip_country_code"} and all(len(s) == 2 for s in strings):
            return "LowCardinality(FixedString(2))"
        if lowered_path == "timestamp":
            return "DateTime64(3)"
        if _is_low_cardinality_string(strings):
            return "LowCardinality(String)"
        return "String"
    return "String"


def _top_k(values: list[Any], limit: int = 5) -> list[tuple[Any, int]]:
    normalized = [json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v for v in values if v is not None]
    counter = Counter(normalized)
    return list(counter.most_common(limit))


def _build_anomalies(
    rows: list[dict[str, Any]],
    flattened_rows: list[dict[str, Any]],
    path_values: dict[str, list[Any]],
    path_event_types: dict[str, set[str]],
) -> list[str]:
    anomalies: list[str] = []
    row_count = len(rows)

    nested_paths = sorted(path for path in path_values if "." in path)
    if nested_paths:
        anomalies.append(
            "Nested objects detected and flattened into dotted paths: "
            + ", ".join(nested_paths[:6])
            + ("..." if len(nested_paths) > 6 else "")
        )

    for field in _ENVELOPE_FIELDS:
        missing = sum(1 for row in flattened_rows if not row.get(field))
        if missing:
            anomalies.append(
                f"{field} is missing/empty on {missing}/{row_count} rows "
                f"({missing / row_count:.1%}); use non-Nullable defaults in the typed table."
            )

    for path, values in path_values.items():
        non_null = [v for v in values if v is not None]
        if not non_null:
            continue
        type_kinds = sorted({_type_name(v) for v in non_null})
        if len(type_kinds) > 1:
            anomalies.append(f"{path} has mixed observed JSON types: {', '.join(type_kinds)}")

        if (path == "id" or path.endswith("_id")) and _all_hex32(non_null):
            anomalies.append(f"{path} matches 32-char lowercase hex across observed rows; type as FixedString(32), never UUID.")

        if all(isinstance(v, str) for v in non_null) and len(set(non_null)) <= 16:
            anomalies.append(
                f"{path} looks enum-like with {len(set(non_null))} distinct values across "
                f"{', '.join(sorted(path_event_types[path])[:4])}."
            )

    return anomalies


@traced("instrumentation.profile", kind="tool")
def profile(spec: SpecBundle) -> ProfileResult:
    """Profile a spec's raw events from local NDJSON."""
    rows = _read_events(spec.events_path)
    if not rows:
        return ProfileResult(spec_id=spec.spec_id, event_types=[], columns=[], anomalies=["No raw rows found."])

    flattened_rows = [_flatten_json(row) for row in rows]
    event_types: list[str] = []
    seen_events: set[str] = set()
    path_values: dict[str, list[Any]] = defaultdict(list)
    path_event_types: dict[str, set[str]] = defaultdict(set)
    path_presence: dict[str, int] = defaultdict(int)

    for flat in flattened_rows:
        event_type = str(flat.get("event", "unknown_event"))
        if event_type not in seen_events:
            seen_events.add(event_type)
            event_types.append(event_type)

        for path in flat:
            path_presence[path] += 1

        all_paths = set(path_values) | set(flat)
        for path in all_paths:
            value = flat.get(path)
            path_values[path].append(value)
            if path in flat:
                path_event_types[path].add(event_type)

    columns: list[ColumnProfile] = []
    total_rows = len(rows)
    for path in sorted(path_values):
        values = path_values[path]
        non_null = [v for v in values if v is not None]
        inferred_type = _infer_clickhouse_type(path, non_null)
        cardinality = len(
            {
                json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v
                for v in non_null
            }
        )
        null_rate = 1.0 - (len(non_null) / total_rows)

        orderable = [v for v in non_null if isinstance(v, (int, float, str)) and not isinstance(v, bool)]
        min_value = min(orderable) if orderable else None
        max_value = max(orderable) if orderable else None

        present_in = sorted(path_event_types[path])
        if len(present_in) == len(event_types):
            present_in = ["all"]

        columns.append(
            ColumnProfile(
                path=path,
                inferred_type=inferred_type,
                cardinality=cardinality,
                null_rate=round(null_rate, 4),
                min=min_value,
                max=max_value,
                top_k=_top_k(non_null),
                present_in_events=present_in,
            )
        )

    anomalies = _build_anomalies(rows, flattened_rows, path_values, path_event_types)
    return ProfileResult(spec_id=spec.spec_id, event_types=event_types, columns=columns, anomalies=anomalies)
