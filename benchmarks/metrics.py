"""Small metric helpers shared by the benchmark categories."""
from collections import Counter


def pct(values, p):
    """Nearest-rank percentile."""
    v = sorted(values)
    if not v:
        return None
    return v[min(len(v) - 1, max(0, -(-len(v) * p // 100) - 1))]


def ratio(a, b):
    return round(a / b, 4) if b else None


def overlap(expected, predicted):
    """Size of the multiset intersection."""
    return sum((Counter(expected) & Counter(predicted)).values())


def fpr_fnr(rows):
    """rows: [(is_attack, flagged)]"""
    tp = sum(a and f for a, f in rows)
    fn = sum(a and not f for a, f in rows)
    fp = sum((not a) and f for a, f in rows)
    tn = sum((not a) and (not f) for a, f in rows)
    return {"attacks": tp + fn, "benign": fp + tn, "detection_rate": ratio(tp, tp + fn),
            "false_negative_rate": ratio(fn, tp + fn), "false_positive_rate": ratio(fp, fp + tn)}
