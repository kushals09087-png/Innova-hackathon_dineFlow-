from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from .models import MealPeriodConfig, Restaurant

VALID_PERIOD_KEYS = ("BREAKFAST", "LUNCH", "EVENING_SNACKS", "DINNER")

DEFAULT_MEAL_PERIODS: list[dict] = [
    {
        "period_key": "BREAKFAST",
        "label": "Breakfast",
        "heading": "Good Morning! Start Your Day Deliciously ☀️",
        "tagline": "Fresh mornings, delicious beginnings.",
        "start_minute": 7 * 60,
        "end_minute": 11 * 60,
        "display_order": 1,
        "is_active": True,
    },
    {
        "period_key": "LUNCH",
        "label": "Lunch",
        "heading": "Good Afternoon! It's Time to Feast 🍽️",
        "tagline": "Freshly prepared meals for a satisfying afternoon.",
        "start_minute": 12 * 60,
        "end_minute": 16 * 60,
        "display_order": 2,
        "is_active": True,
    },
    {
        "period_key": "EVENING_SNACKS",
        "label": "Evening Snacks",
        "heading": "Evenings Taste Better at DineFlow! ✨",
        "tagline": "Little bites, big happiness.",
        "start_minute": 16 * 60,
        "end_minute": 19 * 60,
        "display_order": 3,
        "is_active": True,
    },
    {
        "period_key": "DINNER",
        "label": "Dinner",
        "heading": "Good Evening! Make Dinner Special 🌙",
        "tagline": "End your day with something delicious.",
        "start_minute": 19 * 60 + 30,
        "end_minute": 23 * 60,
        "display_order": 4,
        "is_active": True,
    },
]

LEGACY_DEFAULT_BOUNDS: dict[str, tuple[int, int]] = {
    "BREAKFAST": (6 * 60, 11 * 60),
    "LUNCH": (11 * 60, 16 * 60),
    "EVENING_SNACKS": (16 * 60, 19 * 60),
    "DINNER": (19 * 60, 23 * 60),
}


def validate_timezone(tz_name: str) -> str:
    cleaned = tz_name.strip()
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"Unsupported timezone: {cleaned}") from exc
    return cleaned


def minute_to_hhmm(minute: int) -> str:
    if minute == 1440:
        return "24:00"
    hours, mins = divmod(minute, 60)
    return f"{hours:02d}:{mins:02d}"


def hhmm_to_minute(value: str, *, allow_2400: bool = False) -> int:
    parts = value.strip().split(":")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        raise ValueError("Time must use HH:MM 24-hour format")
    hours, mins = int(parts[0]), int(parts[1])
    if allow_2400 and hours == 24 and mins == 0:
        return 1440
    if not (0 <= hours <= 23 and 0 <= mins <= 59):
        raise ValueError("Time must be between 00:00 and 23:59")
    return hours * 60 + mins


def parse_meal_periods_json(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(p) for p in parsed if str(p) in VALID_PERIOD_KEYS]
    except (ValueError, TypeError):
        pass
    return []


def ensure_restaurant_meal_periods(db: Session, restaurant_id: int) -> list[MealPeriodConfig]:
    existing = (
        db.query(MealPeriodConfig)
        .filter_by(restaurant_id=restaurant_id)
        .order_by(MealPeriodConfig.display_order.asc())
        .all()
    )
    if len(existing) == len(DEFAULT_MEAL_PERIODS):
        return existing
    existing_keys = {row.period_key for row in existing}
    created = False
    for template in DEFAULT_MEAL_PERIODS:
        if template["period_key"] not in existing_keys:
            db.add(MealPeriodConfig(restaurant_id=restaurant_id, **template))
            created = True
    if created:
        db.flush()
        existing = (
            db.query(MealPeriodConfig)
            .filter_by(restaurant_id=restaurant_id)
            .order_by(MealPeriodConfig.display_order.asc())
            .all()
        )
    return existing


def period_contains_minute(period: MealPeriodConfig, minute_of_day: int) -> bool:
    if not period.is_active:
        return False
    start = period.start_minute
    end = period.end_minute
    if start < end:
        return start <= minute_of_day < end
    # Wrap-around past midnight (e.g., 19:00 -> 01:00)
    return minute_of_day >= start or minute_of_day < end


def seconds_until_period_end(period: MealPeriodConfig, local_now: datetime) -> int:
    current_seconds = (local_now.hour * 3600) + (local_now.minute * 60) + local_now.second
    end_seconds = period.end_minute * 60
    if period.start_minute < period.end_minute:
        diff = end_seconds - current_seconds
        return max(1, diff)
    # Wrap-around past midnight
    if local_now.hour * 60 + local_now.minute >= period.start_minute:
        return max(1, (86400 - current_seconds) + end_seconds)
    return max(1, end_seconds - current_seconds)


def seconds_until_period_start(period: MealPeriodConfig, local_now: datetime) -> int:
    current_seconds = (local_now.hour * 3600) + (local_now.minute * 60) + local_now.second
    start_seconds = period.start_minute * 60
    diff = start_seconds - current_seconds
    if diff <= 0:
        diff += 86400
    return max(1, diff)


@dataclass(frozen=True)
class ResolvedMenuWindow:
    timezone: str
    local_now: datetime
    active_period: MealPeriodConfig | None
    next_period: MealPeriodConfig | None
    seconds_until_change: int
    all_periods: list[MealPeriodConfig]
    is_transition: bool = False
    transition_message: str | None = None


def _build_transition_notice(
    periods: list[MealPeriodConfig],
    next_period: MealPeriodConfig | None,
    minute_of_day: int,
) -> tuple[bool, str | None]:
    # Identify a daytime inter-period transition gap (e.g., 11:00–12:00 or 19:00–19:30)
    prev_ended: MealPeriodConfig | None = None
    best_elapsed: int | None = None
    for p in periods:
        if not p.is_active:
            continue
        elapsed = (minute_of_day - p.end_minute) % 1440
        if elapsed < 180 and (best_elapsed is None or elapsed < best_elapsed):
            best_elapsed = elapsed
            prev_ended = p

    if prev_ended is not None and next_period is not None:
        return (
            True,
            f"Menu transition in progress ({prev_ended.label} ended at {minute_to_hhmm(prev_ended.end_minute)}; "
            f"{next_period.label} begins at {minute_to_hhmm(next_period.start_minute)}). "
            "All-day Beverages & Desserts remain available to order.",
        )
    if next_period is not None:
        return (
            False,
            f"Meal service resumes at {minute_to_hhmm(next_period.start_minute)} with {next_period.label}. "
            "All-day Beverages & Desserts remain available.",
        )
    return False, "No active dining period is scheduled at this hour. All-day Beverages & Desserts remain available."


def resolve_menu_window(
    db: Session,
    restaurant: Restaurant,
    now_utc: datetime | None = None,
) -> ResolvedMenuWindow:
    periods = ensure_restaurant_meal_periods(db, restaurant.id)
    try:
        tz = ZoneInfo(restaurant.timezone or "Asia/Kolkata")
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        tz = ZoneInfo("Asia/Kolkata")

    utc_now = now_utc or datetime.now(timezone.utc)
    if utc_now.tzinfo is None:
        utc_now = utc_now.replace(tzinfo=timezone.utc)
    local_now = utc_now.astimezone(tz)
    minute_of_day = local_now.hour * 60 + local_now.minute

    active_period = next((p for p in periods if period_contains_minute(p, minute_of_day)), None)
    active_candidates = [p for p in periods if p.is_active]

    next_period: MealPeriodConfig | None = None
    best_wait: int | None = None
    for candidate in active_candidates:
        if active_period and candidate.id == active_period.id:
            continue
        wait_secs = seconds_until_period_start(candidate, local_now)
        if best_wait is None or wait_secs < best_wait:
            best_wait = wait_secs
            next_period = candidate

    if active_period is not None:
        seconds_until_change = seconds_until_period_end(active_period, local_now)
        is_transition = False
        transition_message = None
    elif best_wait is not None:
        seconds_until_change = best_wait
        is_transition, transition_message = _build_transition_notice(periods, next_period, minute_of_day)
    else:
        seconds_until_change = 300
        is_transition, transition_message = _build_transition_notice(periods, None, minute_of_day)

    return ResolvedMenuWindow(
        timezone=str(tz),
        local_now=local_now,
        active_period=active_period,
        next_period=next_period,
        seconds_until_change=seconds_until_change,
        all_periods=periods,
        is_transition=is_transition,
        transition_message=transition_message,
    )


def serialise_period(period: MealPeriodConfig) -> dict:
    return {
        "id": period.id,
        "period_key": period.period_key,
        "label": period.label,
        "heading": period.heading,
        "tagline": period.tagline,
        "start_time": minute_to_hhmm(period.start_minute),
        "end_time": minute_to_hhmm(period.end_minute),
        "start_minute": period.start_minute,
        "end_minute": period.end_minute,
        "display_order": period.display_order,
        "is_active": period.is_active,
    }
