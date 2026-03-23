"""Shared protocol helpers for newline-delimited JSON messages over TCP."""

from __future__ import annotations

import json
import socket
from typing import Any


class ProtocolError(Exception):
    """Raised when a message violates protocol framing or JSON structure."""


def build_message(
    msg_type: str,
    *,
    req_id: str | None = None,
    player_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    message: dict[str, Any] = {"type": msg_type, "payload": payload or {}}
    if req_id is not None:
        message["req_id"] = req_id
    if player_id is not None:
        message["player_id"] = player_id
    return message


def encode_message(message: dict[str, Any]) -> bytes:
    return (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")


def send_message(sock: socket.socket, message: dict[str, Any]) -> None:
    sock.sendall(encode_message(message))


class MessageStream:
    """Incrementally parses newline-delimited JSON objects from a socket."""

    def __init__(self, sock: socket.socket, chunk_size: int = 4096) -> None:
        self.sock = sock
        self.chunk_size = chunk_size
        self._buffer = ""

    def recv_message(self) -> dict[str, Any] | None:
        while True:
            line = self._read_line()
            if line is None:
                return None
            if not line.strip():
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ProtocolError(f"Malformed JSON: {exc.msg}") from exc
            if not isinstance(data, dict):
                raise ProtocolError("Message must be a JSON object.")
            msg_type = data.get("type")
            if not isinstance(msg_type, str):
                raise ProtocolError("Message field 'type' must be a string.")
            payload = data.get("payload")
            if payload is None:
                data["payload"] = {}
            elif not isinstance(payload, dict):
                raise ProtocolError("Message field 'payload' must be an object.")
            return data

    def _read_line(self) -> str | None:
        while "\n" not in self._buffer:
            chunk = self.sock.recv(self.chunk_size)
            if not chunk:
                if self._buffer.strip():
                    raise ProtocolError("Connection closed with incomplete message.")
                return None
            self._buffer += chunk.decode("utf-8")
        line, self._buffer = self._buffer.split("\n", 1)
        return line
