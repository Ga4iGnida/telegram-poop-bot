"""Backwards-compatible database facade re-exporting from the modular db/ package."""

from db import *  # noqa: F401,F403
from db import (  # noqa: F401
    _CACHE_LOCK,
    _SETTINGS_CACHE,
    _PROFILES_CACHE,
    _CHAT_MEMBERS_CACHE,
    _LOADED_MEMBER_CHATS,
    _RAID_LOCK_GUARD,
    _RAID_USER_LOCKS,
    _get_raid_user_lock,
    _sqlite_connect,
    _db_run,
)
