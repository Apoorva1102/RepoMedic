
import unittest

from shopping_cart import ShoppingCart


class ShoppingCartTests(unittest.TestCase):

    def test_discount_codes_are_independent_between_calls(self):
        cart = ShoppingCart()

        first = cart.add_item("Laptop")
        second = cart.add_item("Phone")

        self.assertEqual(
            first["discount_codes"],
            ["Laptop"],
        )

        self.assertEqual(
            second["discount_codes"],
            ["Phone"],
        )

    def test_items_are_preserved_between_calls(self):
        cart = ShoppingCart()

        cart.add_item("Laptop")
        result = cart.add_item("Phone")

        self.assertEqual(
            result["items"],
            ["Laptop", "Phone"],
        )


if __name__ == "__main__":
    unittest.main()
