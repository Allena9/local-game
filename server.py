"""TCP Catch Phrase game server."""

from __future__ import annotations

import argparse
import errno
import socket
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from game_state import GameState
from protocol import MessageStream, ProtocolError, build_message, send_message

DEFAULT_PORT = 5050


@dataclass
class ClientSession:
    sock: socket.socket
    address: tuple[str, int]
    player_id: str | None = None
    name: str | None = None
    send_lock: threading.Lock = field(default_factory=threading.Lock)


class CatchPhraseServer:
    def __init__(self, host: str, port: int, words_path: Path) -> None:
        self.host = host
        self.port = port
        self.words_path = words_path
        self._game_state = GameState(self._load_words(words_path))
        self._clients_lock = threading.Lock()
        self._sessions_by_socket: dict[socket.socket, ClientSession] = {}
        self._sessions_by_player: dict[str, ClientSession] = {}
        self._running = threading.Event()
        self._server_sock: socket.socket | None = None

    def serve_forever(self) -> None:
        self._running.set()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_sock:
            self._server_sock = server_sock
            server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                server_sock.bind((self.host, self.port))
            except OSError as exc:
                raise RuntimeError(self._format_bind_error(exc)) from exc
            server_sock.listen()
            self.port = server_sock.getsockname()[1]
            print(f"Server listening on {self.host}:{self.port}")
            while self._running.is_set():
                try:
                    client_sock, address = server_sock.accept()
                except OSError:
                    break
                session = ClientSession(sock=client_sock, address=address)
                with self._clients_lock:
                    self._sessions_by_socket[client_sock] = session
                thread = threading.Thread(
                    target=self._handle_client,
                    args=(session,),
                    daemon=True,
                )
                thread.start()

    def shutdown(self) -> None:
        self._running.clear()
        if self._server_sock is not None:
            self._server_sock.close()
        with self._clients_lock:
            sessions = list(self._sessions_by_socket.values())
        for session in sessions:
            self._close_session_socket(session)

    def _handle_client(self, session: ClientSession) -> None:
        print(f"Accepted connection from {session.address[0]}:{session.address[1]}")
        stream = MessageStream(session.sock)
        try:
            while self._running.is_set():
                try:
                    message = stream.recv_message()
                except ProtocolError as exc:
                    self._safe_send(
                        session,
                        build_message(
                            "error",
                            payload={
                                "code": "bad_message",
                                "message": str(exc),
                            },
                        ),
                    )
                    continue

                if message is None:
                    break
                should_close = self._route_message(session, message)
                if should_close:
                    break
        except (ConnectionResetError, BrokenPipeError):
            pass
        finally:
            self._cleanup_session(session)

    def _route_message(self, session: ClientSession, message: dict[str, Any]) -> bool:
        msg_type = message["type"]
        req_id = message.get("req_id")
        payload = message.get("payload", {})
        if msg_type == "join":
            return self._handle_join(session, req_id, payload)
        if msg_type == "state":
            self._handle_state(session, req_id)
            return False
        if msg_type == "start":
            self._handle_start(session, req_id)
            return False
        if msg_type == "correct":
            self._handle_correct(session, req_id)
            return False
        if msg_type == "pass":
            self._handle_pass(session, req_id)
            return False
        if msg_type == "quit":
            self._safe_send(
                session,
                build_message(
                    "ack",
                    req_id=req_id,
                    player_id=session.player_id,
                    payload={"req_id": req_id, "ok": True, "message": "Goodbye."},
                ),
            )
            return True

        self._safe_send(
            session,
            build_message(
                "error",
                req_id=req_id,
                player_id=session.player_id,
                payload={
                    "code": "unknown_type",
                    "message": f"Unknown request type '{msg_type}'.",
                },
            ),
        )
        return False

    def _handle_join(
        self,
        session: ClientSession,
        req_id: str | None,
        payload: dict[str, Any],
    ) -> bool:
        if session.player_id is not None:
            self._safe_send(
                session,
                build_message(
                    "error",
                    req_id=req_id,
                    player_id=session.player_id,
                    payload={
                        "code": "already_joined",
                        "message": "This connection already joined.",
                    },
                ),
            )
            return False

        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            self._safe_send(
                session,
                build_message(
                    "error",
                    req_id=req_id,
                    payload={
                        "code": "bad_payload",
                        "message": "join requires payload.name (string).",
                    },
                ),
            )
            return False
        player = self._game_state.add_player(name.strip())
        session.player_id = player.player_id
        session.name = player.name
        with self._clients_lock:
            self._sessions_by_player[player.player_id] = session

        self._safe_send(
            session,
            build_message(
                "ack",
                req_id=req_id,
                player_id=player.player_id,
                payload={
                    "req_id": req_id,
                    "ok": True,
                    "message": f"Joined as {player.name}.",
                    "player_id": player.player_id,
                },
            ),
        )
        self._broadcast(
            build_message(
                "player_joined",
                payload={
                    "name": player.name,
                    "connected_count": self._game_state.get_public_state()["connected_count"],
                },
            )
        )
        self._broadcast_state()
        self._send_word_to_active_player()
        return False

    def _handle_state(self, session: ClientSession, req_id: str | None) -> None:
        self._safe_send(
            session,
            build_message(
                "state_update",
                req_id=req_id,
                player_id=session.player_id,
                payload=self._game_state.get_public_state(),
            ),
        )
        self._send_word_if_active(session)

    def _handle_start(self, session: ClientSession, req_id: str | None) -> None:
        if not self._require_joined(session, req_id):
            return
        ok, message = self._game_state.start()
        if not ok:
            self._safe_send(
                session,
                build_message(
                    "error",
                    req_id=req_id,
                    player_id=session.player_id,
                    payload={"code": "cannot_start", "message": message},
                ),
            )
            return
        self._safe_send(
            session,
            build_message(
                "ack",
                req_id=req_id,
                player_id=session.player_id,
                payload={"req_id": req_id, "ok": True, "message": message},
            ),
        )
        self._broadcast_state()
        self._send_word_to_active_player()

    def _handle_correct(self, session: ClientSession, req_id: str | None) -> None:
        if not self._require_joined(session, req_id):
            return
        ok, message = self._game_state.apply_correct(session.player_id or "")
        if not ok:
            self._safe_send(
                session,
                build_message(
                    "error",
                    req_id=req_id,
                    player_id=session.player_id,
                    payload={"code": "cannot_correct", "message": message},
                ),
            )
            return
        self._safe_send(
            session,
            build_message(
                "ack",
                req_id=req_id,
                player_id=session.player_id,
                payload={"req_id": req_id, "ok": True, "message": message},
            ),
        )
        self._broadcast_state()
        self._send_word_to_active_player()

    def _handle_pass(self, session: ClientSession, req_id: str | None) -> None:
        if not self._require_joined(session, req_id):
            return
        ok, message = self._game_state.apply_pass(session.player_id or "")
        if not ok:
            self._safe_send(
                session,
                build_message(
                    "error",
                    req_id=req_id,
                    player_id=session.player_id,
                    payload={"code": "cannot_pass", "message": message},
                ),
            )
            return
        self._safe_send(
            session,
            build_message(
                "ack",
                req_id=req_id,
                player_id=session.player_id,
                payload={"req_id": req_id, "ok": True, "message": message},
            ),
        )
        self._broadcast_state()
        self._send_word_to_active_player()

    def _require_joined(self, session: ClientSession, req_id: str | None) -> bool:
        if session.player_id is not None and self._game_state.has_player(session.player_id):
            return True
        self._safe_send(
            session,
            build_message(
                "error",
                req_id=req_id,
                payload={"code": "not_joined", "message": "Call join first."},
            ),
        )
        return False

    def _broadcast_state(self) -> None:
        self._broadcast(build_message("state_update", payload=self._game_state.get_public_state()))

    def _send_word_to_active_player(self) -> None:
        active_player = self._game_state.current_active_player()
        if active_player is None:
            return
        with self._clients_lock:
            active_session = self._sessions_by_player.get(active_player.player_id)
        if active_session is None:
            return
        self._send_word_if_active(active_session)

    def _send_word_if_active(self, session: ClientSession) -> None:
        word = self._game_state.active_word_for_player(session.player_id)
        if word is None:
            return
        self._safe_send(
            session,
            build_message(
                "your_word",
                player_id=session.player_id,
                payload={"word": word},
            ),
        )

    def _broadcast(
        self,
        message: dict[str, Any],
        *,
        exclude_player_id: str | None = None,
    ) -> None:
        with self._clients_lock:
            sessions = list(self._sessions_by_socket.values())
        for session in sessions:
            if exclude_player_id is not None and session.player_id == exclude_player_id:
                continue
            self._safe_send(session, message)

    def _safe_send(self, session: ClientSession, message: dict[str, Any]) -> bool:
        try:
            with session.send_lock:
                send_message(session.sock, message)
            return True
        except (BrokenPipeError, ConnectionResetError, OSError):
            self._cleanup_session(session)
            return False

    def _cleanup_session(self, session: ClientSession) -> None:
        should_announce = False
        left_name = None
        with self._clients_lock:
            self._sessions_by_socket.pop(session.sock, None)
            if session.player_id is not None:
                self._sessions_by_player.pop(session.player_id, None)
        if session.player_id is not None:
            left_name, _was_active = self._game_state.remove_player(session.player_id)
            session.player_id = None
            should_announce = left_name is not None
        self._close_session_socket(session)
        if should_announce and left_name is not None:
            self._broadcast(
                build_message(
                    "player_left",
                    payload={
                        "name": left_name,
                        "connected_count": self._game_state.get_public_state()["connected_count"],
                    },
                )
            )
            self._broadcast_state()
            self._send_word_to_active_player()

    def _close_session_socket(self, session: ClientSession) -> None:
        try:
            session.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            session.sock.close()
        except OSError:
            pass

    @staticmethod
    def _load_words(words_path: Path) -> list[str]:
        if not words_path.exists():
            raise ValueError(f"Word file not found: {words_path}")
        words = [line.strip() for line in words_path.read_text(encoding="utf-8").splitlines()]
        words = [w for w in words if w]
        if not words:
            raise ValueError(f"Word file contains no usable words: {words_path}")
        return words

    def _format_bind_error(self, exc: OSError) -> str:
        if exc.errno == errno.EADDRINUSE:
            return (
                f"Port {self.port} is already in use on {self.host}. "
                "Choose another port, for example `--port 5050`, and use that same port for each client."
            )
        return f"Could not start server on {self.host}:{self.port}: {exc}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Catch Phrase TCP server")
    parser.add_argument("--host", default="0.0.0.0", help="IP address to bind (default: 0.0.0.0)")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"TCP port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--words",
        type=Path,
        default=Path(__file__).resolve().parent / "words.txt",
        help="Path to newline-separated words file",
    )
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    server = CatchPhraseServer(args.host, args.port, args.words)
    try:
        server.serve_forever()
    except RuntimeError as exc:
        print(exc)
    except KeyboardInterrupt:
        print("\nServer shutting down...")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
