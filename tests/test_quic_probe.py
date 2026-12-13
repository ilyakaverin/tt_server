import unittest

from tests.quic_probe import idle_before_reply


class IdleTests(unittest.TestCase):
    def test_only_silence_within_origin_delay_counts(self):
        self.assertEqual(idle_before_reply(10, 18, [1, 2, 18.1], 4), 8)
        self.assertEqual(idle_before_reply(10, 18, [9, 12.5, 19], 4), 5.5)

    def test_keepalive_or_exact_timeout_invalidates_measurement(self):
        for packet in (14, 17.9, 18):
            with self.subTest(packet=packet), self.assertRaisesRegex(ValueError, "silent"):
                idle_before_reply(10, 18, [9, packet], 4)

    def test_missing_handshake_is_not_silence(self):
        for packets in ([], [11, 12]):
            with self.subTest(packets=packets), self.assertRaisesRegex(ValueError, "handshake"):
                idle_before_reply(10, 18, packets, 4)
