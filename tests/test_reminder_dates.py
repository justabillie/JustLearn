import unittest
from reminders import due_after_study
class ReminderDateTests(unittest.TestCase):
    def test_next_day_only(self):
        learned={1:"2026-12-15",2:"2026-12-14"}
        self.assertFalse(due_after_study(learned,1,"2026-12-15"))
        self.assertTrue(due_after_study(learned,1,"2026-12-16"))
        self.assertTrue(due_after_study(learned,2,"2026-12-15"))
        self.assertFalse(due_after_study(learned,3,"2026-12-16"))
