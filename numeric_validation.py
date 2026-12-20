"""Shared scalar finiteness check without coercion or domain-specific limits."""

import math


def is_finite_number(value: object) -> bool:
    """Reject unsupported scalars and conversion overflow without changing values.

    Callers retain their own TypeError/ValueError and range contracts. Only
    overflow from the finiteness conversion is normalized, never other errors.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False
    

def require_positive_finite_number(value: object, name: str) -> None:
    """Require a finite, positive number without coercing the value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number.")
    if not is_finite_number(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive.")