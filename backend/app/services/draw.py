import random


class DrawNotFound(Exception):
    """Nenhuma permutação válida foi encontrada dentro do limite de tentativas."""


def draw(
    participants: list[int],
    forbidden: dict[int, set[int]],
    max_attempts: int = 10_000,
    rng: random.Random | None = None,
) -> dict[int, int]:
    """Sorteia quem tira quem.

    Embaralha e rejeita permutações inválidas (auto-sorteio ou par proibido). Como cada
    tentativa é uma permutação uniforme, o resultado é uniforme entre as permutações válidas.
    """
    rng = rng or random.SystemRandom()
    receivers = list(participants)
    for _ in range(max_attempts):
        rng.shuffle(receivers)
        if all(
            receiver != giver and receiver not in forbidden.get(giver, ())
            for giver, receiver in zip(participants, receivers, strict=True)
        ):
            return dict(zip(participants, receivers, strict=True))
    raise DrawNotFound
