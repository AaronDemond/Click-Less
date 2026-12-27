"""Needs Practice V1: settings, classification, score text and sort keys."""

from __future__ import annotations

from fractions import Fraction

NEEDS_PRACTICE_TAB = 3
SCORE_COLUMN = 10

NEEDS_PRACTICE_DEFAULTS = {
    "needs_practice_min_attempts": 10,
    "needs_practice_threshold_percent": 60,
    "needs_practice_recent_n": 20,
    "needs_practice_window": "recent",
}

EXCLUDED = "excluded"
INSUFFICIENT = "insufficient"
UNAVAILABLE = "unavailable"
NEEDS_PRACTICE = "needs_practice"
MEETS_TARGET = "meets_target"


def _as_int(value, default, minimum, maximum):
    if type(value) is bool or type(value) is not int:
        return default
    if minimum <= value <= maximum:
        return value
    return default


def needs_practice_settings(raw=None):
    """Return Needs Practice preferences, filling defaults for missing or invalid keys."""
    source = raw or {}
    settings = dict(NEEDS_PRACTICE_DEFAULTS)
    settings["needs_practice_min_attempts"] = _as_int(
        source.get("needs_practice_min_attempts", settings["needs_practice_min_attempts"]),
        10, 1, 1000)
    settings["needs_practice_threshold_percent"] = _as_int(
        source.get("needs_practice_threshold_percent", settings["needs_practice_threshold_percent"]),
        60, 1, 100)
    settings["needs_practice_recent_n"] = _as_int(
        source.get("needs_practice_recent_n", settings["needs_practice_recent_n"]),
        20, 1, 1000)
    window = source.get("needs_practice_window", settings["needs_practice_window"])
    if window in ("lifetime", "recent"):
        settings["needs_practice_window"] = window
    return settings


def needs_practice_keys():
    return tuple(NEEDS_PRACTICE_DEFAULTS)


def classify_shortcut(shortcut, lifetime, window_stats, settings):
    """Classify one shortcut from committed mixed-trial counts."""
    if shortcut.reference_only:
        return EXCLUDED
    successes, attempts = lifetime if lifetime else (0, 0)
    minimum = settings["needs_practice_min_attempts"]
    if attempts < minimum:
        return INSUFFICIENT
    expected = attempts if settings["needs_practice_window"] == "lifetime" else min(
        settings["needs_practice_recent_n"], attempts)
    window_successes, window_attempts = window_stats if window_stats else (0, 0)
    if (window_attempts != expected or window_attempts <= 0
            or not 0 <= window_successes <= window_attempts):
        return UNAVAILABLE
    below_target = 100 * window_successes < settings["needs_practice_threshold_percent"] * window_attempts
    return NEEDS_PRACTICE if below_target else MEETS_TARGET


def format_needs_practice_score(successes, attempts, threshold_percent):
    """Format a Success Rate cell, keeping a qualifying rate visibly below the target."""
    if attempts <= 0:
        return "—"
    raw = 100.0 * successes / attempts
    rounded = f"{raw:.2f}%"
    fraction = f"({successes}/{attempts})"
    if successes == 0:
        return f"0.00% {fraction}"
    if rounded == "0.00%":
        return f"<0.01% {fraction}"
    qualifies = 100 * successes < threshold_percent * attempts
    if qualifies and float(rounded[:-1]) >= threshold_percent:
        return f"<{threshold_percent:.2f}% {fraction}"
    return f"{rounded} {fraction}"


def insufficient_score_text(lifetime_attempts, minimum):
    return f"Not enough data. {lifetime_attempts} of {minimum} scored attempts."


def score_description(settings, successes, attempts, lifetime_attempts):
    """Return the full Success Rate tooltip and accessible description."""
    target = settings["needs_practice_threshold_percent"]
    if settings["needs_practice_window"] == "lifetime":
        return (f"Lifetime. {successes} successes in {attempts} scored attempts. "
                f"Target {target}%. Passive and Train combined.")
    recent_n = settings["needs_practice_recent_n"]
    if attempts < recent_n:
        window = f"{successes} successes in {attempts} scored attempts available."
        limit = f" Recent window {recent_n}."
    else:
        window = f"{successes} successes in the last {recent_n} scored attempts."
        limit = ""
    return (f"Recent. {window}{limit} {lifetime_attempts} lifetime scored attempts. "
            f"Target {target}%. Passive and Train combined.")


def score_sort_key(successes, attempts, action, shortcut_id, descending=False):
    """Exact rate sort. Unscored rows stay after scored rows in both directions."""
    tie = (action.casefold(), shortcut_id)
    if attempts <= 0:
        return (1, 0, *tie)
    rate = Fraction(successes, attempts)
    primary = -rate if descending else rate
    return (0, primary, *tie)


def tab_label(count, unavailable=False):
    if unavailable:
        return "Needs Practice (—)"
    return f"Needs Practice ({count})"


def recent_label(recent_n):
    return f"Recent ({recent_n})"


def tab_tooltip(settings):
    threshold = settings["needs_practice_threshold_percent"]
    minimum = settings["needs_practice_min_attempts"]
    recent_n = settings["needs_practice_recent_n"]
    attempt_word = "attempt" if minimum == 1 else "attempts"
    if settings["needs_practice_window"] == "lifetime":
        return (f"Below {threshold}% success over all scored attempts. "
                f"Requires at least {minimum} lifetime scored {attempt_word}.")
    window_word = "attempt" if recent_n == 1 else "attempts"
    return (f"Below {threshold}% success over up to the last {recent_n} scored {window_word}. "
            f"Requires at least {minimum} lifetime scored {attempt_word}.")


def empty_state(scope_rows, evaluated, qualifying, matching, settings, searching, reference_only):
    """Return the first matching empty-state heading and body, or None to show rows."""
    minimum = settings["needs_practice_min_attempts"]
    if not scope_rows and reference_only:
        return ("No shortcuts to practice here.",
                "Every shortcut here is a Reference shortcut. Reference shortcuts are for lookup and are not scored.")
    if not evaluated:
        attempt_phrase = ("1 scored attempt" if minimum == 1
                          else f"{minimum} scored attempts")
        return ("Not enough practice data yet.",
                f"Complete at least {attempt_phrase} on a shortcut to evaluate its performance.\n"
                "Passive practice counts when Shortcut display is set to Hide shortcut or Reveal button. "
                "Train counts in hard mode. Practice with the keys showing does not count.")
    if evaluated and not qualifying:
        missing = len(scope_rows) - len(evaluated)
        body = "All evaluated shortcuts are meeting your performance target."
        if missing == 1:
            body += "\n1 shortcut doesn't have enough attempts yet."
        elif missing > 1:
            body += f"\n{missing} shortcuts don't have enough attempts yet."
        return ("You're all caught up!", body)
    if qualifying and not matching and searching:
        return ("No matching shortcuts found.", "Try adjusting your search.")
    return None
