"""No-op robot adapter. The default when no physical robot SDK is wired."""
from __future__ import annotations

from ..core.types import SessionState
from ..logging_setup import get_logger

_logger = get_logger(__name__)


class NullRobotAdapter:
    async def initialize(self) -> None:
        _logger.info("null_robot_adapter_initialized")

    async def shutdown(self) -> None:
        _logger.info("null_robot_adapter_shutdown")

    async def on_state_change(self, state: SessionState) -> None:
        _logger.debug("robot_state_change", state=state.value)

    async def set_mute(self, muted: bool) -> None:
        _logger.debug("robot_mute", muted=muted)

    async def signal_listening(self) -> None:
        _logger.debug("robot_signal_listening")

    async def signal_speaking(self) -> None:
        _logger.debug("robot_signal_speaking")
