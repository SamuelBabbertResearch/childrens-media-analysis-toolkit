"""Transition intervals retain endpoints; boundary scoring uses their midpoint."""
import math

GRADUAL_TYPES = frozenset({"fade_in", "fade_out", "dissolve"})
TIMING_COLUMNS = ["start_sec", "end_sec", "duration_sec", "timing_basis", "timing_schema"]


def set_transition_time(row, seconds=None, *, start=None, end=None):
    """Return a new row, never infer endpoints for a historical point mark."""
    result = dict(row)
    if start is not None or end is not None:
        if row.get("type") == "hard_cut":
            raise ValueError("Hard cuts have one frame, not a range.")
        if start is None or end is None:
            raise ValueError("Set both start and end.")
        start, end = float(start), float(end)
        if not all(math.isfinite(v) for v in (start, end)) or start < 0 or end <= start:
            raise ValueError("End must be later than start; times must be finite and nonnegative.")
        seconds = (start + end) / 2
        result.update(start_sec=start, end_sec=end, duration_sec=end-start,
                      timing_basis="interval_midpoint", timing_schema=2)
    else:
        seconds = float(seconds)
        for key in TIMING_COLUMNS:
            result.pop(key, None)
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Time must be finite and nonnegative.")
    result["timestamp_sec"] = seconds
    millis = round(seconds * 1000)
    hours, rem = divmod(millis, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    result["timestamp_hms"] = f"{hours:02}:{minutes:02}:{secs:02}.{ms:03}"
    return result
