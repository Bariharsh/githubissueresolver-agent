"""Offline fixture with scripted model decisions and a deliberately invalid first edit."""
from .agent import Action, Edit


class Demo:
    name = "offline:shop"
    number = 1
    sha = "offline"
    truncated = False
    files = {"shop.py": "def total(prices, tax):\n    return sum(prices) * tax\n"}

    def snapshot(self):
        return {"title": "Checkout drops subtotal", "body": "total([100], 0.1) should be 110."}

    def read(self, path):
        return self.files[path]


def scripted(context):
    turn = len(context["steps"])
    if turn == 0:
        return Action(action="read", path="shop.py").model_dump_json()
    before = "    return subtotal * tax" if turn == 1 else "    return sum(prices) * tax"
    return Action(
        action="finish", diagnosis="The function returns only tax. Add the subtotal.",
        tests="Check total([100], 0.1) == 110 and total([20], 0) == 20.",
        edits=[Edit(path="shop.py", before=before,
                    after="    subtotal = sum(prices)\n    return subtotal + subtotal * tax")],
    ).model_dump_json()
