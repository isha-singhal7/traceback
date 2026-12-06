def apply_discount(price, pct):
    return price - price * pct / 10

def checkout(price):
    return apply_discount(price, 20)