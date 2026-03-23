from pathlib import Path
import errno
import unittest

from server import CatchPhraseServer, DEFAULT_PORT, parse_args


class ServerTests(unittest.TestCase):
    def test_parse_args_uses_non_conflicting_default_port(self) -> None:
        args = parse_args([])
        self.assertEqual(args.port, DEFAULT_PORT)

    def test_parse_args_allows_port_override(self) -> None:
        args = parse_args(["--port", "5000"])
        self.assertEqual(args.port, 5000)

    def test_bind_error_message_mentions_alternate_port(self) -> None:
        server = CatchPhraseServer("0.0.0.0", 5000, Path("words.txt"))
        error = OSError(errno.EADDRINUSE, "Address already in use")
        message = server._format_bind_error(error)
        self.assertIn("Port 5000 is already in use", message)
        self.assertIn("--port 5050", message)


if __name__ == "__main__":
    unittest.main()
