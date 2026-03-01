from __future__ import annotations

from collections import defaultdict
from threading import RLock

from .config import ContextConfig
from .schemas import ChatMessage


class SessionContextManager:
    def __init__(self, context_config: ContextConfig) -> None:
        self._config = context_config
        self._sessions: dict[str, list[ChatMessage]] = defaultdict(list)
        self._lock = RLock()

    def update_config(self, context_config: ContextConfig) -> None:
        with self._lock:
            self._config = context_config

    def list_sessions(self) -> list[str]:
        with self._lock:
            return sorted(self._sessions.keys())

    def dump_sessions(self) -> dict[str, list[dict[str, str]]]:
        with self._lock:
            return {
                session_id: [msg.model_dump() for msg in messages]
                for session_id, messages in self._sessions.items()
            }

    def load_sessions(self, sessions: dict[str, list[dict[str, str]]]) -> None:
        with self._lock:
            self._sessions.clear()
            for session_id, raw_messages in sessions.items():
                parsed = [ChatMessage.model_validate(msg) for msg in raw_messages]
                self._sessions[session_id] = self._trim(parsed)

    def reset_session(self, session_id: str) -> None:
        with self._lock:
            self._sessions[session_id] = []

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def get_history(self, session_id: str) -> list[ChatMessage]:
        with self._lock:
            return list(self._sessions[session_id])

    def append(self, session_id: str, messages: list[ChatMessage]) -> list[ChatMessage]:
        with self._lock:
            self._sessions[session_id].extend(messages)
            trimmed = self._trim(self._sessions[session_id])
            self._sessions[session_id] = trimmed
            return list(trimmed)

    def build_context(self, session_id: str, request_messages: list[ChatMessage], include_history: bool) -> list[ChatMessage]:
        with self._lock:
            base = list(self._sessions[session_id]) if include_history else []
            merged = base + request_messages
            return self._trim(merged)

    def _trim(self, messages: list[ChatMessage]) -> list[ChatMessage]:
        if not messages:
            return []

        system_message = None
        non_system: list[ChatMessage] = []
        for msg in messages:
            if msg.role == "system" and system_message is None and self._config.preserve_system_prompt:
                system_message = msg
            else:
                non_system.append(msg)

        if self._config.strategy == "messages":
            keep = non_system[-self._config.max_messages :]
        else:
            keep = self._token_trim(non_system, self._config.token_budget)

        if system_message:
            return [system_message, *keep]
        return keep

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        if not text:
            return 0
        return max(1, len(text) // 4)

    def _token_trim(self, messages: list[ChatMessage], budget: int) -> list[ChatMessage]:
        kept_reversed: list[ChatMessage] = []
        total = 0

        for msg in reversed(messages):
            cost = self._estimate_tokens(msg.content)
            if kept_reversed and total + cost > budget:
                break
            if not kept_reversed and cost > budget:
                kept_reversed.append(msg)
                break
            kept_reversed.append(msg)
            total += cost

        return list(reversed(kept_reversed))
