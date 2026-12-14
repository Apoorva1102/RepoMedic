class ShoppingCart:

    def __init__(self):
        self.items = []

    def add_item(self, item, discount_codes=[]):
        """
        Add an item and its applicable discount codes.

        Each call should maintain its own discount codes.
        """
        discount_codes.append(item)
        self.items.append(item)

        return {
            "items": self.items.copy(),
            "discount_codes": discount_codes.copy(),
        }
