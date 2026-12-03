"""Tiny calculator library — seeded demo repo for SlopGate.

One real planted bug: divide() has no zero guard.
Everything else is healthy.
"""


def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def multiply(a, b):
    return a * b


def divide(a, b):
    # PLANTED BUG: no guard for b == 0 -> ZeroDivisionError.
    return a / b


def average(values):
    if not values:
        return 0.0
    return sum(values) / len(values)


def greet(name):
    return f"hello, {name}"
