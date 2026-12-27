"""Adaptive Selection V1: mixed accuracy, cooldown, and the three draw modes."""

from __future__ import annotations

SELECTION_DEFAULTS = {
    "selection_mode": 1,
    "accuracy_window": "lifetime",
    "recent_n": 20,
    "cooldown": 10,
    "mode1_alpha": 0.70,
    "mode1_k": 1.50,
    "mode2_priority_weight": 0.60,
    "mode2_performance_weight": 0.40,
    "mode3_priority_share": 0.60,
    "mode3_performance_share": 0.30,
    "mode3_random_share": 0.10,
    "mode3_alpha": 0.70,
}

# Keep more than the maximum cooldown so ineligible history IDs can be skipped.
COOLDOWN_HISTORY_LIMIT = 1000
MAX_COOLDOWN = 100


def two_decimals(value):
    return round(float(value) + 1e-12, 2)


def cents(value):
    return int(round(float(value) * 100))


def shares_add_to_one(*values):
    return sum(cents(value) for value in values) == 100


def _as_int(value, default, minimum, maximum):
    if type(value) is bool or type(value) is not int:
        try:
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            elif isinstance(value, str) and value.strip().lstrip("-").isdigit():
                value = int(value)
            else:
                return default
        except (TypeError, ValueError):
            return default
    if minimum <= value <= maximum:
        return value
    return default


def _as_decimal(value, default, minimum, maximum):
    try:
        number = two_decimals(value)
    except (TypeError, ValueError):
        return default
    if minimum <= number <= maximum:
        return number
    return default


def selection_settings(raw=None):
    """Return Adaptive Selection V1 settings, filling defaults for missing or invalid values."""
    source = raw or {}
    settings = dict(SELECTION_DEFAULTS)
    mode = source.get("selection_mode", settings["selection_mode"])
    if mode in (1, 2, 3, "1", "2", "3"):
        settings["selection_mode"] = int(mode)
    window = source.get("accuracy_window", settings["accuracy_window"])
    if window in ("lifetime", "recent"):
        settings["accuracy_window"] = window
    settings["recent_n"] = _as_int(source.get("recent_n", settings["recent_n"]), 20, 1, 1000)
    settings["cooldown"] = _as_int(source.get("cooldown", settings["cooldown"]), 10, 1, MAX_COOLDOWN)
    settings["mode1_alpha"] = _as_decimal(source.get("mode1_alpha", settings["mode1_alpha"]), 0.70, 0.00, 3.00)
    settings["mode1_k"] = _as_decimal(source.get("mode1_k", settings["mode1_k"]), 1.50, 0.00, 10.00)
    settings["mode3_alpha"] = _as_decimal(source.get("mode3_alpha", settings["mode3_alpha"]), 0.70, 0.00, 3.00)
    priority_weight = _as_decimal(
        source.get("mode2_priority_weight", settings["mode2_priority_weight"]), 0.60, 0.00, 1.00)
    performance_weight = _as_decimal(
        source.get("mode2_performance_weight", settings["mode2_performance_weight"]), 0.40, 0.00, 1.00)
    if shares_add_to_one(priority_weight, performance_weight):
        settings["mode2_priority_weight"] = priority_weight
        settings["mode2_performance_weight"] = performance_weight
    shares = (
        _as_decimal(source.get("mode3_priority_share", settings["mode3_priority_share"]), 0.60, 0.00, 1.00),
        _as_decimal(source.get("mode3_performance_share", settings["mode3_performance_share"]), 0.30, 0.00, 1.00),
        _as_decimal(source.get("mode3_random_share", settings["mode3_random_share"]), 0.10, 0.00, 1.00),
    )
    if shares_add_to_one(*shares):
        settings["mode3_priority_share"], settings["mode3_performance_share"], settings["mode3_random_share"] = shares
    return settings


def smoothed_accuracy(successes, attempts):
    """Laplace-smoothed mixed accuracy. No trials starts at 0.50."""
    successes = max(0, int(successes))
    attempts = max(0, int(attempts))
    if successes > attempts:
        successes = attempts
    return (successes + 1) / (attempts + 2)


def mixed_accuracy(stats):
    """Return smoothed A and whether the shortcut has any mixed-trial history."""
    successes, attempts = stats if stats else (0, 0)
    return smoothed_accuracy(successes, attempts), attempts > 0


def mode1_weight(priority, accuracy, alpha, k):
    return (priority ** alpha) * (1 + k * (1 - accuracy))


def mode2_weight(priority, accuracy, priority_weight, performance_weight):
    return priority_weight * (priority / 10) + performance_weight * (1 - accuracy)


def apply_cooldown(candidates, history, cooldown):
    """Drop recently shown eligible shortcuts. Cooldown shrinks to the current eligible set."""
    eligible = list(candidates)
    count = len(eligible)
    if count <= 1:
        return eligible
    blocked_needed = min(max(int(cooldown) - 1, 0), count - 1)
    if blocked_needed <= 0:
        return eligible
    eligible_ids = {shortcut.id for shortcut in eligible}
    recent_displays = [shortcut_id for shortcut_id in (history or ()) if shortcut_id in eligible_ids]
    blocked_ids = set(recent_displays[-blocked_needed:])
    remaining = [shortcut for shortcut in eligible if shortcut.id not in blocked_ids]
    return remaining or eligible


def apply_skip(candidates, skipped_id):
    """Keep Train Skip from repeating the skipped shortcut when another remains."""
    remaining = list(candidates)
    if skipped_id is None or len(remaining) <= 1:
        return remaining
    filtered = [shortcut for shortcut in remaining if shortcut.id != skipped_id]
    return filtered or remaining


def _draw(candidates, weights, rng):
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise ValueError("Adaptive selection needs at least one shortcut.")
    if not any(weight > 0 for weight in weights):
        weights = [1.0] * len(candidates)
    return rng.choices(candidates, weights=weights, k=1)[0]


def _accuracy_map(candidates, trial_stats):
    stats = trial_stats or {}
    mapped = {}
    for shortcut in candidates:
        mapped[shortcut.id] = mixed_accuracy(stats.get(shortcut.id))
    return mapped


def choose_from_pool(candidates, weights, rng):
    return _draw(candidates, weights, rng)


def choose_mode3(candidates, settings, accuracy, rng):
    shares = (
        settings["mode3_priority_share"],
        settings["mode3_performance_share"],
        settings["mode3_random_share"],
    )
    pick = rng.random()
    cumulative = 0.0
    pool = next((name for name, share in zip(("priority", "performance", "random"), shares) if share > 0),
                "priority")
    for name, share in zip(("priority", "performance", "random"), shares):
        cumulative += share
        if share > 0 and pick < cumulative:
            pool = name
            break
    if pool == "performance" and not any(accuracy[shortcut.id][1] for shortcut in candidates):
        pool = "priority"
    if pool == "priority":
        alpha = settings["mode3_alpha"]
        weights = [shortcut.priority ** alpha for shortcut in candidates]
        return choose_from_pool(candidates, weights, rng)
    if pool == "performance":
        weights = [1 - accuracy[shortcut.id][0] for shortcut in candidates]
        return choose_from_pool(candidates, weights, rng)
    return choose_from_pool(candidates, [1.0] * len(candidates), rng)


def choose_adaptive_shortcut(candidates, settings, trial_stats, cooldown_history, rng, skipped_id=None):
    """Choose one eligible shortcut after cooldown and the optional Train Skip rule."""
    if not candidates:
        raise ValueError("Adaptive selection needs at least one shortcut.")
    resolved = selection_settings(settings)
    remaining = apply_cooldown(candidates, cooldown_history, resolved["cooldown"])
    remaining = apply_skip(remaining, skipped_id)
    if len(remaining) == 1:
        return remaining[0]
    accuracy = _accuracy_map(remaining, trial_stats)
    mode = resolved["selection_mode"]
    if mode == 2:
        weights = [
            mode2_weight(shortcut.priority, accuracy[shortcut.id][0],
                         resolved["mode2_priority_weight"], resolved["mode2_performance_weight"])
            for shortcut in remaining
        ]
        return choose_from_pool(remaining, weights, rng)
    if mode == 3:
        return choose_mode3(remaining, resolved, accuracy, rng)
    weights = [
        mode1_weight(shortcut.priority, accuracy[shortcut.id][0],
                     resolved["mode1_alpha"], resolved["mode1_k"])
        for shortcut in remaining
    ]
    return choose_from_pool(remaining, weights, rng)


def remember_display(history, shortcut_id, limit=COOLDOWN_HISTORY_LIMIT):
    updated = list(history or ())
    updated.append(shortcut_id)
    if len(updated) > limit:
        updated = updated[-limit:]
    return updated
