import unittest

from client import DEFAULT_PORT, parse_args


class ClientTests(unittest.TestCase):
    def test_parse_args_uses_updated_default_port(self) -> None:
        args = parse_args([])
        self.assertEqual(args.port, DEFAULT_PORT)

    def test_parse_args_allows_port_override(self) -> None:
        args = parse_args(["--port", "5000"])
        self.assertEqual(args.port, 5000)


if __name__ == "__main__":
    unittest.main()
