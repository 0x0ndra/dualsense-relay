import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import acl_delay
from hci_timing import events


class MonitorTests(unittest.TestCase):
    def parse(self, lines):
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(lines)), redirect_stdout(output):
            acl_delay.main()
        return output.getvalue()

    def test_both_links_in_one_completion_event(self):
        monitor = []
        for handle in (11, 13):
            monitor.extend(events(bytes([2, handle, 0, 0, 0]), 0, 1.0))
        batch = bytes([4, 19, 9, 2, 11, 0, 1, 0, 13, 0, 1, 0])
        self.assertEqual(list(events(batch[:-1], None, 1.02)), [])
        monitor.extend(events(batch, None, 1.02))
        result = self.parse("\n".join(monitor))
        self.assertEqual(result.count("HCI completion: n=1 avg=20.0"), 2)
        self.assertEqual(result.count("unconfirmed at end: 0"), 2)

    def test_batch_across_midnight(self):
        result = self.parse("""< ACL Data TX: Handle 6 23:59:59.998
< ACL Data TX: Handle 6 00:00:00.002
> HCI Event: Number of Completed Packets 00:00:00.005
    Handle: 6
    Count: 2
""")
        self.assertIn("tx gap: n=1 avg=4.0", result)
        self.assertIn("outstanding after TX: p95=2 max=2 packets", result)
        self.assertIn("HCI completion: n=2 avg=5.0 p95=7.0", result)

    def test_reused_handle_and_missing_timestamps(self):
        result = self.parse("""< ACL Data TX: Handle 5 1.000
> HCI Event: Disconnect Complete 1.100
    Handle: 5
< ACL Data TX: Handle 5
< ACL Data TX: Handle 5 3.000
> HCI Event: Number of Completed Packets 3.002
    Handle: 5
    Count: 1
""")
        self.assertNotIn("tx gap", result)
        self.assertIn("outstanding after TX: p95=1 max=1 packets", result)
        self.assertIn("HCI completion: n=1 avg=2.0", result)
        self.assertIn("unconfirmed at end: 0", result)


if __name__ == "__main__":
    unittest.main()
