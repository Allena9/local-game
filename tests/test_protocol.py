import socket
import unittest

from protocol import MessageStream, ProtocolError, build_message, send_message


class ProtocolTests(unittest.TestCase):
    def test_round_trip_message(self) -> None:
        left, right = socket.socketpair()
        try:
            send_message(left, build_message("state", req_id="r1", payload={}))
            stream = MessageStream(right)
            msg = stream.recv_message()
            self.assertIsNotNone(msg)
            assert msg is not None
            self.assertEqual(msg["type"], "state")
            self.assertEqual(msg["req_id"], "r1")
            self.assertEqual(msg["payload"], {})
        finally:
            left.close()
            right.close()

    def test_malformed_json_raises(self) -> None:
        left, right = socket.socketpair()
        try:
            left.sendall(b'{"type":"state","payload":\n')
            stream = MessageStream(right)
            with self.assertRaises(ProtocolError):
                stream.recv_message()
        finally:
            left.close()
            right.close()


if __name__ == "__main__":
    unittest.main()
