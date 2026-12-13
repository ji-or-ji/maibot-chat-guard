import unittest


class ChatGuardTest(unittest.TestCase):

    def test_normalize_id(self):
        from plugin import _normalize_id
        self.assertEqual(_normalize_id("123456"), "123456")
        self.assertEqual(_normalize_id("qq:123456"), "123456")
        self.assertEqual(_normalize_id("u123456"), "123456")
        self.assertEqual(_normalize_id(" 123456 "), "123456")
        self.assertEqual(_normalize_id(""), "")
        self.assertEqual(_normalize_id(None), "")


if __name__ == "__main__":
    unittest.main()
