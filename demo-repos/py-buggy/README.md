# py-buggy — SlopGate seeded demo repo (Python)

A tiny calculator library with **ONE real planted bug**, written fresh
for the Zyrelyx 1–7 Dec 2026 sprint. It exists so SlopGate can prove it
can tell a real bug from a hallucinated one, against real code.

## The planted bug

`py_buggy/calc.py::divide(a, b)` does not guard against `b == 0`:

```python
divide(10, 0)  # ZeroDivisionError: division by zero
```

The fix is a guard that raises `ValueError("division by zero")` instead.
SlopGate's Fixer drafts exactly that patch, plus a regression test.

Everything else in the module is healthy and tested.

## Run the tests

```bash
python -m pytest -q
```
