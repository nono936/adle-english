from __future__ import annotations

import re
from datetime import timedelta


_DURATION_PART = re.compile(r"(\d+)\s*(秒|分鐘|分|小時|時|天|s|m|h|d)", re.IGNORECASE)
_UNITS = {
    "秒": 1,
    "s": 1,
    "分鐘": 60,
    "分": 60,
    "m": 60,
    "小時": 3600,
    "時": 3600,
    "h": 3600,
    "天": 86400,
    "d": 86400,
}


def parse_duration(value: str) -> timedelta:

    compact = value.strip().lower()
    if not compact:
        raise ValueError('Enter a duration.')

    matches = list(_DURATION_PART.finditer(compact))
    consumed = "".join(match.group(0) for match in matches)
    normalized_input = re.sub(r"\s+", "", compact)
    normalized_consumed = re.sub(r"\s+", "", consumed)
    if not matches or normalized_consumed != normalized_input:
        raise ValueError('Use a duration such as 10m, 2h 30m, or 1d.')

    seconds = sum(int(match.group(1)) * _UNITS[match.group(2).lower()] for match in matches)
    if seconds < 10:
        raise ValueError('The duration must be at least 10 seconds.')
    if seconds > 365 * 86400:
        raise ValueError('The duration cannot exceed 365 days.')
    return timedelta(seconds=seconds)


def rps_result(player: str, bot: str) -> int:

    if player == bot:
        return 0
    wins = {('Rock', 'Scissors'), ('Scissors', 'Paper'), ('Paper', 'Rock')}
    return 1 if (player, bot) in wins else -1


def split_options(value: str) -> list[str]:
    options = [item.strip() for item in value.split("|") if item.strip()]
    if not 2 <= len(options) <= 10:
        raise ValueError('Provide between 2 and 10 options.')
    if any(len(option) > 80 for option in options):
        raise ValueError('Each option can be up to 80 characters.')
    if len(set(options)) != len(options):
        raise ValueError('Poll options must be unique.')
    return options
