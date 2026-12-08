import random
from collections import Counter
from itertools import permutations

import pytest

from app.errors import AppError
from app.phone import format_phone, normalize_phone
from app.services.draw import DrawNotFound, draw


def is_valid(pairs: dict[int, int], forbidden: dict[int, set[int]]) -> bool:
    return sorted(pairs) == sorted(pairs.values()) and all(
        g != r and r not in forbidden.get(g, ()) for g, r in pairs.items()
    )


def test_draw_never_self_or_forbidden_and_is_a_permutation() -> None:
    rng = random.Random(1)
    for _ in range(2000):
        n = rng.randint(2, 12)
        people = list(range(n))
        forbidden = {g: {r for r in people if r != g and rng.random() < 0.15} for g in people}
        try:
            pairs = draw(people, forbidden, max_attempts=2000)
        except DrawNotFound:
            continue
        assert is_valid(pairs, forbidden)


def test_draw_is_uniform_over_valid_permutations() -> None:
    people = [0, 1, 2, 3]
    forbidden = {0: {1}}
    valid = [
        p for p in permutations(people) if is_valid(dict(zip(people, p, strict=True)), forbidden)
    ]
    rng = random.Random(42)
    runs = 6000
    counts = Counter(tuple(draw(people, forbidden, rng=rng).values()) for _ in range(runs))

    assert set(counts) == set(valid)
    expected = runs / len(valid)
    assert all(abs(c - expected) < expected * 0.2 for c in counts.values())


def test_impossible_draw_raises() -> None:
    with pytest.raises(DrawNotFound):
        draw([1, 2], {1: {2}}, max_attempts=50)


def test_normalize_phone_accepts_formatted_input() -> None:
    assert normalize_phone("(11) 91234-5678") == "11912345678"


@pytest.mark.parametrize(
    "raw", ["", "1191234567", "119123456789", "11812345678", "10912345678", "+5511912345678"]
)
def test_normalize_phone_rejects_invalid(raw: str) -> None:
    with pytest.raises(AppError) as exc:
        normalize_phone(raw)
    assert exc.value.code == "PHONE_INVALID"


def test_format_phone() -> None:
    assert format_phone("11912345678") == "(11) 91234-5678"
