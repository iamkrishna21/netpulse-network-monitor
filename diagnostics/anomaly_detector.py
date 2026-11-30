from statistics import mean, pstdev

WINDOW = 24
MIN_BASELINE = 8


def key(row):
    return row["kind"], row["target"], row.get("port"), row.get("query")


def detect(rows, previous):
    """previous contains prior complete cycles in chronological order, never the candidate."""
    history = {}
    for cycle in previous[-WINDOW:]:
        for row in cycle:
            history.setdefault(key(row), []).append(row)
    findings = []
    for row in rows:
        past = history.get(key(row), [])
        common = dict(kind=row["kind"], target=row["target"], port=row.get("port"), query=row.get("query"))
        if row["state"] == "failed" and len(past) >= 2 and all(x["state"] == "failed" for x in past[-2:]):
            findings.append(
                dict(
                    **common,
                    metric="failure_streak",
                    current=3,
                    mean=None,
                    sd=None,
                    baseline_n=2,
                    threshold=3,
                    detail="At least three consecutive observed failures.",
                )
            )
        # A floor prevents near-zero variance from flagging negligible noise.
        for field, floor in (
            ("avg_ms", 5),
            ("loss_pct", 10),
            ("jitter_ms", 5),
            ("connect_ms", 5),
            ("dns_ms", 5),
        ):
            value = row.get(field)
            values = [r[field] for r in past if r.get(field) is not None]
            if value is None or len(values) < MIN_BASELINE:
                continue
            center, sd = mean(values), pstdev(values)
            boundary = center + max(3 * sd, floor)
            if value > boundary:
                findings.append(
                    dict(
                        **common,
                        metric=field,
                        current=value,
                        mean=round(center, 3),
                        sd=round(sd, 3),
                        baseline_n=len(values),
                        threshold=round(boundary, 3),
                        detail="Above the rolling mean plus the larger of 3 SD and the noise floor.",
                    )
                )
    return findings
