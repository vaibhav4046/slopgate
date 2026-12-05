PRICES = {"widget": 9.99, "gadget": 24.50}
DISCOUNTS = {"SAVE10": 0.10}
STOCK = {"widget": 12, "gadget": 3}


def get_price(item):
    return {"item": item, "price": PRICES[item]}


def total(prices):
    return round(sum(prices), 2)


def apply_discount(amount, code):
    return round(amount * (1 - DISCOUNTS.get(code, 0)), 2)


def send_receipt(order):
    return {"sent": order["id"]}


def sync_inventory():
    return len(STOCK)
