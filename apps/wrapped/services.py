"""Wrapped - a user's year in training. See docs/WRAPPED.md.

Three layers, kept apart so each stays testable on its own:

- `compute_stats(user, year)` reads history and returns plain,
  JSON-safe figures in canonical units (kg, meters, seconds) - what gets
  frozen into WrappedYear.stats once the year is over.
- `get_wrapped(user, year)` decides between a frozen snapshot and a live
  computation, and does the freezing.
- `present(stats, user)` turns stored figures into display values in the
  owner's units - what the slides and the share image both render.
"""

import secrets
import zoneinfo
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dates import MONTHS, WEEKDAYS

from apps.activities.models import Activity
from apps.core import units as core_units
from apps.records.models import PersonalRecord
from apps.records.one_rep_max import OneRepMaxCalculator
from apps.workouts.models import ExerciseSet, WorkoutSession, WorkoutSessionStatus

from .models import WrappedYear
from .themes import THEMES

#: A year's Wrapped opens on this day of December.
RELEASE_MONTH = 12
RELEASE_DAY = 1

#: Bumped when compute_stats' output shape changes, so a template can
#: tell an older frozen snapshot from a newer one if it ever needs to.
STATS_VERSION = 1

TOP_EXERCISES = 5
TOP_MUSCLE_GROUPS = 3
TOP_GAINS = 3
TOP_ACTIVITY_TYPES = 3

#: For the "that's N elephants" line - a round figure for an adult
#: African elephant, which is the point: it's a picture, not a unit.
ELEPHANT_KG = Decimal("6000")

_one_rep_max = OneRepMaxCalculator()


# --- Time --------------------------------------------------------------


def _user_zone(user):
    try:
        return zoneinfo.ZoneInfo(user.timezone or "UTC")
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return zoneinfo.ZoneInfo("UTC")


def user_today(user):
    """Today in the owner's timezone, not the request's - the public link
    is opened by visitors in any timezone, and "is the year over" has to
    mean the same thing for all of them."""
    return timezone.now().astimezone(_user_zone(user)).date()


def release_date(year):
    return date(year, RELEASE_MONTH, RELEASE_DAY)


def _year_bounds(user, year):
    zone = _user_zone(user)
    return datetime(year, 1, 1, tzinfo=zone), datetime(year + 1, 1, 1, tzinfo=zone)


def is_released(user, year):
    return user_today(user) >= release_date(year)


def is_year_over(user, year):
    return user_today(user).year > year


# --- Which years -------------------------------------------------------


def years_with_data(user):
    """Every calendar year (owner's timezone) with at least one completed
    workout or logged activity, newest first."""
    zone = _user_zone(user)
    started = WorkoutSession.objects.filter(
        user=user, status=WorkoutSessionStatus.COMPLETED
    ).values_list("started_at", flat=True)
    years = {moment.astimezone(zone).year for moment in started}
    years.update(
        Activity.objects.filter(user=user).values_list("date__year", flat=True).distinct()
    )
    return sorted(years, reverse=True)


def available_years(user):
    """The years whose Wrapped the user can open: any year with data whose
    release day has come."""
    return [year for year in years_with_data(user) if is_released(user, year)]


def upcoming_year(user):
    """This year, if it has data but its Wrapped isn't out yet - so the
    list page can say when it arrives. None otherwise."""
    year = user_today(user).year
    if not is_released(user, year) and year in years_with_data(user):
        return year
    return None


def has_data_in(user, year):
    start, end = _year_bounds(user, year)
    return (
        WorkoutSession.objects.filter(
            user=user,
            status=WorkoutSessionStatus.COMPLETED,
            started_at__gte=start,
            started_at__lt=end,
        ).exists()
        or Activity.objects.filter(user=user, date__year=year).exists()
    )


def is_available(user, year):
    return is_released(user, year) and has_data_in(user, year)


def fresh_wrapped_year(user):
    """The year to point the dashboard at in December: this year's
    Wrapped, if it's out and there's something in it. None otherwise."""
    today = user_today(user)
    if today.month == RELEASE_MONTH and is_available(user, today.year):
        return today.year
    return None


# --- Computing ---------------------------------------------------------


def _decimal(value):
    return str(Decimal(value).quantize(Decimal("0.01")))


def _exercise_name(performed_exercise):
    return performed_exercise.exercise_name or performed_exercise.exercise.name


def _longest_run(sorted_values, step):
    """Longest run of consecutive values in a sorted, de-duplicated list,
    where `step(a, b)` says whether b directly follows a."""
    if not sorted_values:
        return 0
    longest = current = 1
    for previous, value in zip(sorted_values, sorted_values[1:], strict=False):
        current = current + 1 if step(previous, value) else 1
        longest = max(longest, current)
    return longest


def _completed_sessions(user, year):
    start, end = _year_bounds(user, year)
    return WorkoutSession.objects.filter(
        user=user,
        status=WorkoutSessionStatus.COMPLETED,
        started_at__gte=start,
        started_at__lt=end,
    )


def _year_totals(user, year):
    """The handful of figures the "vs last year" slide compares."""
    sessions = list(_completed_sessions(user, year).only("started_at", "ended_at"))
    volume = sum(
        (
            s.weight * s.reps
            for s in ExerciseSet.objects.filter(
                performed_exercise__session__in=[s.pk for s in sessions], is_warmup=False
            ).only("weight", "reps")
        ),
        Decimal("0"),
    )
    duration = sum((s.ended_at - s.started_at for s in sessions if s.ended_at), timedelta())
    activity_count = Activity.objects.filter(user=user, date__year=year).count()
    return {
        "workouts": len(sessions),
        "volume_kg": _decimal(volume),
        "duration_seconds": int(duration.total_seconds()),
        "activities": activity_count,
    }


def compute_stats(user, year):
    """Every figure a Wrapped shows, in canonical units and JSON-safe
    types. Counts only completed workouts, like the rest of analytics;
    volume and set counts skip warmups but keep failed sets (the work
    still happened), while the heaviest lift and strength gains skip
    failed sets too, the same rule a PR follows."""
    zone = _user_zone(user)
    start, end = _year_bounds(user, year)
    sessions = list(_completed_sessions(user, year).order_by("started_at"))
    session_ids = [s.pk for s in sessions]
    local_day = {s.pk: s.started_at.astimezone(zone).date() for s in sessions}

    sets = list(
        ExerciseSet.objects.filter(performed_exercise__session__in=session_ids, is_warmup=False)
        .select_related("performed_exercise__exercise")
        .prefetch_related("performed_exercise__exercise__primary_muscle_groups")
    )

    total_volume = Decimal("0")
    total_reps = 0
    per_exercise = defaultdict(lambda: {"name": "", "sets": 0, "volume": Decimal("0")})
    per_muscle = defaultdict(lambda: {"name": "", "sets": 0})
    # exercise -> day -> best estimated 1RM that day
    daily_best = defaultdict(dict)
    heaviest = None
    for exercise_set in sets:
        performed = exercise_set.performed_exercise
        volume = exercise_set.weight * exercise_set.reps
        total_volume += volume
        total_reps += exercise_set.reps

        entry = per_exercise[performed.exercise_id]
        entry["name"] = entry["name"] or _exercise_name(performed)
        entry["sets"] += 1
        entry["volume"] += volume

        for muscle_group in performed.exercise.primary_muscle_groups.all():
            muscle = per_muscle[muscle_group.pk]
            muscle["name"] = muscle_group.name
            muscle["sets"] += 1

        if exercise_set.is_failure or exercise_set.weight <= 0:
            continue
        if heaviest is None or exercise_set.weight > heaviest[0]:
            heaviest = (exercise_set.weight, exercise_set.reps, _exercise_name(performed))
        day = local_day[performed.session_id]
        estimate = _one_rep_max.estimate(exercise_set.weight, exercise_set.reps)
        days = daily_best[performed.exercise_id]
        if estimate > days.get(day, Decimal("0")):
            days[day] = estimate

    gains = []
    for exercise_id, days in daily_best.items():
        if len(days) < 2:
            continue
        ordered = [days[day] for day in sorted(days)]
        first, peak = ordered[0], max(ordered)
        if peak > first:
            gains.append((peak - first, exercise_id, first, peak))
    gains.sort(key=lambda item: item[0], reverse=True)

    training_days = sorted(set(local_day.values()))
    weeks = sorted({day - timedelta(days=day.weekday()) for day in training_days})
    months = Counter(day.month for day in local_day.values())
    weekdays = Counter(day.weekday() for day in local_day.values())
    duration = sum((s.ended_at - s.started_at for s in sessions if s.ended_at), timedelta())

    records = PersonalRecord.objects.filter(
        user=user, achieved_at__gte=start, achieved_at__lt=end
    )

    activities = list(
        Activity.objects.filter(user=user, date__year=year).select_related("activity_type")
    )
    per_type = defaultdict(
        lambda: {"name": "", "count": 0, "duration": timedelta(), "distance": Decimal("0")}
    )
    for activity in activities:
        entry = per_type[activity.activity_type_id]
        entry["name"] = activity.activity_type.name
        entry["count"] += 1
        entry["duration"] += activity.duration
        entry["distance"] += activity.distance or Decimal("0")
    top_types = sorted(per_type.values(), key=lambda e: (e["count"], e["duration"]), reverse=True)

    previous = _year_totals(user, year - 1)
    if not (previous["workouts"] or previous["activities"]):
        previous = None

    return {
        "version": STATS_VERSION,
        "year": year,
        "workouts": len(sessions),
        "training_days": len(training_days),
        "duration_seconds": int(duration.total_seconds()),
        "volume_kg": _decimal(total_volume),
        "sets": len(sets),
        "reps": total_reps,
        "longest_streak_days": _longest_run(training_days, lambda a, b: (b - a).days == 1),
        "longest_streak_weeks": _longest_run(weeks, lambda a, b: (b - a).days == 7),
        "busiest_month": (
            {"month": months.most_common(1)[0][0], "workouts": months.most_common(1)[0][1]}
            if months
            else None
        ),
        "favorite_weekday": (
            {"weekday": weekdays.most_common(1)[0][0], "workouts": weekdays.most_common(1)[0][1]}
            if weekdays
            else None
        ),
        "top_exercises": [
            {"name": e["name"], "sets": e["sets"], "volume_kg": _decimal(e["volume"])}
            for e in sorted(
                per_exercise.values(), key=lambda e: (e["sets"], e["volume"]), reverse=True
            )[:TOP_EXERCISES]
        ],
        "top_muscle_groups": [
            {"name": m["name"], "sets": m["sets"]}
            for m in sorted(per_muscle.values(), key=lambda m: m["sets"], reverse=True)[
                :TOP_MUSCLE_GROUPS
            ]
        ],
        "heaviest_lift": (
            {"name": heaviest[2], "weight_kg": _decimal(heaviest[0]), "reps": heaviest[1]}
            if heaviest
            else None
        ),
        "prs": records.count(),
        "pr_exercises": records.values("exercise").distinct().count(),
        "strength_gains": [
            {
                "name": per_exercise[exercise_id]["name"],
                "from_kg": _decimal(first),
                "to_kg": _decimal(peak),
            }
            for _gain, exercise_id, first, peak in gains[:TOP_GAINS]
        ],
        "activities": {
            "count": len(activities),
            "duration_seconds": int(
                sum((a.duration for a in activities), timedelta()).total_seconds()
            ),
            "distance_m": _decimal(
                sum((a.distance or Decimal("0") for a in activities), Decimal("0"))
            ),
            "top_types": [
                {
                    "name": t["name"],
                    "count": t["count"],
                    "duration_seconds": int(t["duration"].total_seconds()),
                    "distance_m": _decimal(t["distance"]),
                }
                for t in top_types[:TOP_ACTIVITY_TYPES]
            ],
        },
        "previous": previous,
    }


# --- Snapshot ----------------------------------------------------------


def _row(user, year):
    try:
        with transaction.atomic():
            row, _created = WrappedYear.objects.get_or_create(user=user, year=year)
    except IntegrityError:
        # Two first views at once - the other request made the row.
        row = WrappedYear.objects.get(user=user, year=year)
    return row


def get_wrapped(user, year):
    """`(row, stats)` for an available year. A finished year's figures
    are frozen on first view and served from the snapshot ever after;
    the running year's are computed fresh every time."""
    row = _row(user, year)
    if row.finalized_at and row.stats is not None:
        return row, row.stats
    stats = compute_stats(user, year)
    if is_year_over(user, year):
        row.stats = stats
        row.finalized_at = timezone.now()
        row.save(update_fields=["stats", "finalized_at", "updated_at"])
    return row, stats


def set_theme(row, theme_key):
    if theme_key not in THEMES:
        raise ValueError(f"Unknown Wrapped theme: {theme_key!r}")
    row.theme = theme_key
    row.save(update_fields=["theme", "updated_at"])


def enable_sharing(row):
    """Turn the public link on. Keeps an existing token, so pressing the
    button twice doesn't break a link already sent somewhere."""
    if not row.share_token:
        row.share_token = secrets.token_urlsafe(24)
        row.save(update_fields=["share_token", "updated_at"])
    return row.share_token


def disable_sharing(row):
    row.share_token = None
    row.save(update_fields=["share_token", "updated_at"])


def shared_wrapped(token):
    """The row behind a public link, or None. A link only works while the
    year is still available, so a token can't be used to reach a
    Wrapped before its release day."""
    if not token:
        return None
    row = WrappedYear.objects.select_related("user").filter(share_token=token).first()
    if row is None or not row.user.is_active or not is_released(row.user, row.year):
        return None
    return row


# --- Presenting --------------------------------------------------------


@dataclass(frozen=True)
class Figure:
    """A number ready to render: `value` is already rounded and in the
    owner's unit, `unit` is the label after it (may be empty)."""

    value: Decimal | int
    unit: str = ""


@dataclass(frozen=True)
class NamedFigure:
    name: str
    figure: Figure
    detail: str = ""


@dataclass
class Presentation:
    year: int
    workouts: int
    training_days: int
    hours: Decimal
    volume: Figure
    sets: int
    reps: int
    elephants: Decimal
    longest_streak_days: int
    longest_streak_weeks: int
    busiest_month: str | None
    busiest_month_workouts: int
    favorite_weekday: str | None
    favorite_weekday_workouts: int
    top_exercises: list
    top_muscle_groups: list
    heaviest_lift: NamedFigure | None
    prs: int
    pr_exercises: int
    strength_gains: list
    activity_count: int
    activity_hours: Decimal
    activity_distance: Figure | None
    top_activity_types: list
    previous_year: int | None
    workouts_change_percent: int | None
    volume_change_percent: int | None
    previous_workouts: int | None
    has_gym: bool = field(default=False)
    has_activities: bool = field(default=False)


def _hours(seconds):
    return (Decimal(seconds) / Decimal(3600)).quantize(Decimal("0.1"))


def _change_percent(current, previous):
    previous = Decimal(previous)
    if previous <= 0:
        return None
    return int(((Decimal(current) - previous) / previous * 100).to_integral_value())


def _weight(kg_text, unit_system):
    value = core_units.kg_to_display(Decimal(kg_text), unit_system)
    return Figure(value.quantize(Decimal("1")), core_units.weight_unit_label(unit_system))


def _distance(meters_text, unit_system):
    meters = Decimal(meters_text)
    if meters <= 0:
        return None
    if unit_system == "imperial":
        return Figure(core_units.meters_to_miles(meters).quantize(Decimal("0.1")), "mi")
    return Figure(core_units.meters_to_km(meters).quantize(Decimal("0.1")), "km")


def present(stats, user):
    """Stored figures -> display values in `user`'s (the owner's) units.
    Names (exercises, muscle groups, activity types) stay as stored;
    templates and the image run them through gettext, like every other
    built-in name in the app."""
    unit_system = getattr(user, "unit_system", "metric")
    volume_kg = Decimal(stats["volume_kg"])
    activities = stats["activities"]
    previous = stats.get("previous")
    busiest = stats.get("busiest_month")
    weekday = stats.get("favorite_weekday")
    heaviest = stats.get("heaviest_lift")
    elephants = volume_kg / ELEPHANT_KG
    elephants = elephants.quantize(Decimal("1") if elephants >= 10 else Decimal("0.1"))

    return Presentation(
        year=stats["year"],
        workouts=stats["workouts"],
        training_days=stats["training_days"],
        hours=_hours(stats["duration_seconds"]),
        volume=_weight(stats["volume_kg"], unit_system),
        sets=stats["sets"],
        reps=stats["reps"],
        elephants=elephants,
        longest_streak_days=stats["longest_streak_days"],
        longest_streak_weeks=stats["longest_streak_weeks"],
        busiest_month=MONTHS[busiest["month"]] if busiest else None,
        busiest_month_workouts=busiest["workouts"] if busiest else 0,
        favorite_weekday=WEEKDAYS[weekday["weekday"]] if weekday else None,
        favorite_weekday_workouts=weekday["workouts"] if weekday else 0,
        top_exercises=[
            NamedFigure(e["name"], Figure(e["sets"])) for e in stats["top_exercises"]
        ],
        top_muscle_groups=[
            NamedFigure(m["name"], Figure(m["sets"])) for m in stats["top_muscle_groups"]
        ],
        heaviest_lift=(
            NamedFigure(
                heaviest["name"],
                _weight(heaviest["weight_kg"], unit_system),
                detail=str(heaviest["reps"]),
            )
            if heaviest
            else None
        ),
        prs=stats["prs"],
        pr_exercises=stats["pr_exercises"],
        strength_gains=[
            NamedFigure(
                g["name"],
                _weight(g["to_kg"], unit_system),
                detail=str(_weight(g["from_kg"], unit_system).value),
            )
            for g in stats["strength_gains"]
        ],
        activity_count=activities["count"],
        activity_hours=_hours(activities["duration_seconds"]),
        activity_distance=_distance(activities["distance_m"], unit_system),
        top_activity_types=[
            NamedFigure(
                t["name"],
                Figure(t["count"]),
                detail=str(_hours(t["duration_seconds"])),
            )
            for t in activities["top_types"]
        ],
        previous_year=stats["year"] - 1 if previous else None,
        workouts_change_percent=(
            _change_percent(stats["workouts"], previous["workouts"]) if previous else None
        ),
        volume_change_percent=(
            _change_percent(volume_kg, Decimal(previous["volume_kg"])) if previous else None
        ),
        previous_workouts=previous["workouts"] if previous else None,
        has_gym=stats["workouts"] > 0,
        has_activities=activities["count"] > 0,
    )
