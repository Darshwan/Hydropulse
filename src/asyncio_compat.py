"""Asyncio compatibility helpers for Windows subprocess support."""

from __future__ import annotations

import asyncio
import os


def ensure_windows_proactor_event_loop() -> None:
    if os.name != "nt":
        return

    policy = asyncio.get_event_loop_policy()
    if isinstance(policy, asyncio.WindowsProactorEventLoopPolicy):
        return

    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
