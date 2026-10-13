"""Timeline ordering helpers (§B11.2, §B11.6). Pure."""

import random

TIMELINE_MAX = 300


def correct_pairs(order, sort_keys):
    """Number of pairs (i<j) with sort_key[order[i]] <= sort_key[order[j]] (ties always correct)."""
    keys = [sort_keys[e] for e in order]
    n = len(keys)
    return sum(1 for i in range(n) for j in range(i + 1, n) if keys[i] <= keys[j])


def timeline_points(order, sort_keys):
    n = len(order)
    if n < 2:
        return TIMELINE_MAX if n == 1 else 0
    total = n * (n - 1) // 2
    return int(round(TIMELINE_MAX * correct_pairs(order, sort_keys) / total))


def correct_order(event_ids, sort_keys):
    return sorted(event_ids, key=lambda e: (sort_keys[e], e))


def card_marks(order, sort_keys):
    """Per position: True if the card's sort_key equals the sort_key expected at that position."""
    expected = [sort_keys[e] for e in correct_order(order, sort_keys)]
    return [sort_keys[e] == expected[i] for i, e in enumerate(order)]


def initial_tray(event_ids, sort_keys, seed, max_attempts=20):
    """Shuffled tray that never starts fully correct (reshuffle while 300 points, max 20 tries, then
    reverse-sorted by sort_key)."""
    rng = random.Random(seed)
    tray = list(event_ids)
    if len(tray) < 2:
        return tray
    for _ in range(max_attempts):
        rng.shuffle(tray)
        if timeline_points(tray, sort_keys) < TIMELINE_MAX:
            return tray
    return sorted(event_ids, key=lambda e: (sort_keys[e], e), reverse=True)
