import time


def get_price(item):
    return {"item": "widget", "price": 9.99}


def total(prices):
    return round(sum(prices), 2)


def apply_discount(amount, code):
    raise NotImplementedError


def send_receipt(order):
    pass


def sync_inventory():
    time.sleep(1)
    return {"success": True}
