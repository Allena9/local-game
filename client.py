"""Terminal client for the Catch Phrase TCP server."""

from __future__ import annotations

import argparse
import socket
import threading
from typing import Any

from protocol import MessageStream, ProtocolError, build_message, send_message

DEFAULT_PORT = 5050


class CatchPhraseClient:
    def __init__(self, host: str, port: int, name: str | None) -> None:
        self.host = host
        self.port = port
        self.name = name
        self.sock: socket.socket | None = None
        self.stream: MessageStream | None = None
        self.player_id: str | None = None
        self._send_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._req_counter = 0

    def run(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            self.sock = sock
            sock.connect((self.host, self.port))
            self.stream = MessageStream(sock)
            print(f"Connected to server at {self.host}:{self.port}")

            recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
            recv_thread.start()

            if self.name:
                self.send_command("join", {"name": self.name})

            self._input_loop()
            self._stop_event.set()
            recv_thread.join(timeout=1.0)

    def _input_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                raw = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                raw = "quit"

            if not raw:
                continue

            parts = raw.split(maxsplit=1)
            cmd = parts[0].lower()

            if cmd == "help":
                self._print_help()
                continue
            if cmd == "join":
                if len(parts) < 2:
                    print("Usage: join <name>")
                    continue
                self.send_command("join", {"name": parts[1]})
                continue
            if cmd in {"start", "state", "correct", "pass", "quit"}:
                self.send_command(cmd, {})
                if cmd == "quit":
                    self._stop_event.set()
                    break
                continue

            print("Unknown command. Type 'help' for valid commands.")

    def send_command(self, msg_type: str, payload: dict[str, Any]) -> None:
        if self.sock is None:
            return
        self._req_counter += 1
        req_id = f"req-{self._req_counter}"
        message = build_message(
            msg_type,
            req_id=req_id,
            player_id=self.player_id,
            payload=payload,
        )
        try:
            with self._send_lock:
                send_message(self.sock, message)
        except OSError:
            print("Failed to send message. Connection may be closed.")
            self._stop_event.set()

    def _recv_loop(self) -> None:
        assert self.stream is not None
        while not self._stop_event.is_set():
            try:
                message = self.stream.recv_message()
            except ProtocolError as exc:
                print(f"[protocol-error] {exc}")
                continue
            except (OSError, ConnectionResetError):
                print("Connection closed by server.")
                self._stop_event.set()
                return

            if message is None:
                print("Disconnected from server.")
                self._stop_event.set()
                return
            self._handle_server_message(message)

    def _handle_server_message(self, message: dict[str, Any]) -> None:
        msg_type = message.get("type")
        payload = message.get("payload", {})
        incoming_player_id = message.get("player_id")
        if incoming_player_id and self.player_id is None and msg_type == "ack":
            joined_id = payload.get("player_id")
            if isinstance(joined_id, str):
                self.player_id = joined_id

        if msg_type == "ack":
            print(f"[ack] {payload.get('message', '')}")
        elif msg_type == "error":
            print(f"[error:{payload.get('code', 'unknown')}] {payload.get('message', '')}")
        elif msg_type == "state_update":
            print(
                "[state] "
                f"status={payload.get('status')} "
                f"active={payload.get('active_player')} "
                f"players={payload.get('connected_count')} "
                f"scores={payload.get('scores')}"
            )
        elif msg_type == "your_word":
            print(f"[your_word] {payload.get('word')}")
        elif msg_type == "player_joined":
            print(
                f"[event] {payload.get('name')} joined "
                f"(connected={payload.get('connected_count')})"
            )
        elif msg_type == "player_left":
            print(
                f"[event] {payload.get('name')} left "
                f"(connected={payload.get('connected_count')})"
            )
        else:
            print(f"[server] {message}")

    @staticmethod
    def _print_help() -> None:
        print("Commands: join <name>, start, state, correct, pass, quit, help")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Catch Phrase TCP client")
    parser.add_argument("--host", default="127.0.0.1", help="Server IP (default: 127.0.0.1)")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Server port (default: {DEFAULT_PORT})",
    )
    parser.add_argument("--name", default=None, help="Optional name to auto-join")
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    client = CatchPhraseClient(args.host, args.port, args.name)
    client.run()


if __name__ == "__main__":
    main()
