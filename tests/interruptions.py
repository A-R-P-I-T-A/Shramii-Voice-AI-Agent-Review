import unittest
from backend.intent import interrupt, offline


class Conversation(unittest.TestCase):
    def test_landmark(self):
        self.assertFalse(interrupt("Near Fire Station at 11 am")[0])

    def test_negative(self):
        self.assertFalse(interrupt("No smoke or burning smell, only a leak")[0])
        self.assertTrue(interrupt("No smoke but sparks")[0])

    def test_contact(self):
        self.assertEqual(interrupt("Do not call before 11"), (False, False, True))
        self.assertEqual(interrupt("Please never call me again"), (False, True, False))
        self.assertEqual(interrupt("Sparks, do not call again"), (True, True, False))

    def test_local(self):
        for msg, h in [
            ("Washer leaking near Blue Gate at 9 am", 9),
            ("मशीन बंद है, मंदिर के पास सुबह 11 बजे", 11),
        ]:
            data = offline(msg, [])
            self.assertEqual(data["slot"], h)
            self.assertTrue(data["problem"] and data["landmark"])
