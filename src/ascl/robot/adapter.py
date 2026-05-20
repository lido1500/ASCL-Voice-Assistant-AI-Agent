"""Protocol for robot-specific actions.

Every integration point with the physical robot (LEDs, head pose, mute,
wake gesture) goes through this interface so that swapping the robot SDK
touches exactly one file (null_adapter.py -> your real adapter).

Python 3.8 compatible --- uses typing.Protocol (PEP 544).
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..core.types import SessionState


@runtime_checkable
class RobotAdapter(Protocol):
    """Hardware abstraction for the lab robot."""

    async def initialize(self) -> None:
        """Open any SDK connections. Called once at startup."""
        ...

    async def shutdown(self) -> None:
        """Close connections cleanly."""
        ...

    async def on_state_change(self, state: SessionState) -> None:
        """Notify the robot of a new session state (e.g., to set LEDs)."""
        ...

    async def set_mute(self, muted: bool) -> None:
        """Mute/unmute the robot's internal speaker path if distinct from
        the sound device used by the software (e.g., prevent echo)."""
        ...

    async def signal_listening(self) -> None:
        """Hook for an attention cue (pulse LED, tilt head)."""
        ...

    async def signal_speaking(self) -> None:
        """Hook for a speaking cue."""
        ...
