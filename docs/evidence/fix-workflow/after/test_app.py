from app import apply_discount, send_receipt, total


def test_total():
    assert total([1.005, 2]) == 3.0


def test_discount():
    assert apply_discount(100, "SAVE10") == 90
    assert apply_discount(100, "BAD") == 100


def test_receipt():
    assert send_receipt({"id": 1}) == {"sent": 1}
