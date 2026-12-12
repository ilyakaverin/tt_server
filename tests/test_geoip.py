import unittest
from lib.geoip import decode, varint


def blob(number, data):
    return bytes([(number << 3) | 2, len(data)]) + data


def entry(cidr, extra=b""):
    return blob(1, blob(1, b"IN-RU") + blob(2, cidr) + extra)


class GeoIPTest(unittest.TestCase):
    def test_ipv4(self):
        cidr = blob(1, bytes([192, 0, 2, 0])) + bytes([16, 24])
        self.assertEqual(str(decode(entry(cidr), "IN-RU")[0]), "192.0.2.0/24")

    def test_ipv6(self):
        cidr = blob(1, bytes.fromhex("20010db8000000000000000000000000")) + bytes([16, 32])
        self.assertEqual(str(decode(entry(cidr), "IN-RU")[0]), "2001:db8::/32")

    def test_invalid(self):
        cidr = blob(1, bytes([192, 0, 2, 0])) + bytes([16, 24])
        for data in (b"", entry(cidr)[:-1], entry(cidr, bytes([24, 1])), entry(cidr, blob(1, b"IN-RU")), entry(cidr + bytes([16, 24])), entry(blob(1, bytes(4)))):
            with self.subTest(data=data), self.assertRaises(ValueError):
                decode(data, "IN-RU")
        with self.assertRaises(ValueError):
            decode(entry(cidr), "OTHER")
        with self.assertRaises(ValueError):
            varint(bytes([255])*10, 0)
