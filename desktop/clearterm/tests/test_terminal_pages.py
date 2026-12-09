"""The Test Terminal's copy of the made-up pages (desktop/test-terminal/pages.h) matches clearterm/stress.py."""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class TerminalPagesTest(unittest.TestCase):
    def test_pages_h_is_up_to_date(self):
        tool = os.path.join(HERE, "..", "tools", "make_terminal_pages.py")
        r = subprocess.run([sys.executable, tool, "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
