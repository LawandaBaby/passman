"""Генератор паролей и оценка надёжности."""
import math
import secrets
import string

LOWER = string.ascii_lowercase
UPPER = string.ascii_uppercase
DIGITS = string.digits
SYMBOLS = "!@#$%^&*()-_=+[]{};:,.?"

MIN_LENGTH = 8
MAX_LENGTH = 64


def generate_password(length: int = 16, lower: bool = True, upper: bool = True,
                      digits: bool = True, symbols: bool = True) -> str:
    """Криптостойкая генерация. Из каждого выбранного набора берётся минимум один символ."""
    if not MIN_LENGTH <= length <= MAX_LENGTH:
        raise ValueError(f"Длина должна быть от {MIN_LENGTH} до {MAX_LENGTH}")
    sets = [s for s, on in ((LOWER, lower), (UPPER, upper),
                            (DIGITS, digits), (SYMBOLS, symbols)) if on]
    if not sets:
        raise ValueError("Выберите хотя бы один набор символов")

    chars = [secrets.choice(s) for s in sets]
    pool = "".join(sets)
    chars += [secrets.choice(pool) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def estimate_strength(password: str):
    """Грубая оценка: энтропия = длина * log2(размер алфавита). Возвращает (бит, метка)."""
    if not password:
        return 0.0, "пусто"
    pool = 0
    if any(c in LOWER for c in password):
        pool += len(LOWER)
    if any(c in UPPER for c in password):
        pool += len(UPPER)
    if any(c in DIGITS for c in password):
        pool += len(DIGITS)
    if any(not c.isalnum() for c in password):
        pool += len(SYMBOLS)
    if any(c.isalpha() and not c.isascii() for c in password):
        pool += 66  # кириллица и прочие не-ASCII буквы, приблизительно
    bits = len(password) * math.log2(max(pool, 2))
    if bits < 40:
        label = "слабый"
    elif bits < 60:
        label = "средний"
    elif bits < 80:
        label = "хороший"
    else:
        label = "сильный"
    return bits, label
