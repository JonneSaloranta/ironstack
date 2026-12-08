import io
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.activities.models import Activity, ActivityType
from apps.exercises.models import Exercise, MuscleGroup
from apps.workouts import services as workout_services

from . import image as wrapped_image
from . import services
from .models import WrappedYear
from .themes import THEMES

User = get_user_model()
UTC = ZoneInfo("UTC")


def _today(day):
    return mock.patch("apps.wrapped.services.user_today", return_value=day)


def _session(user, exercise, sets, *, at, minutes=60, complete=True, warmups=()):
    """A session started at `at` (aware) with `sets` = [(weight, reps), ...]."""
    session = workout_services.start_session(user, workout=None)
    performed = workout_services.add_performed_exercise(session, exercise)
    for weight, reps in sets:
        workout_services.log_set(performed, weight=Decimal(weight), reps=reps)
    for weight, reps in warmups:
        workout_services.log_set(performed, weight=Decimal(weight), reps=reps, is_warmup=True)
    if complete:
        workout_services.complete_session(session)
    session.started_at = at
    session.ended_at = at + timedelta(minutes=minutes) if complete else None
    session.save(update_fields=["started_at", "ended_at"])
    return session


def _at(year, month, day, hour=12, zone=UTC):
    return datetime(year, month, day, hour, tzinfo=zone)


class WrappedTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="lifter", password="s3cret-pass")
        self.squat = Exercise.objects.create(name="Wrapped Squat", owner=None)
        self.bench = Exercise.objects.create(name="Wrapped Bench", owner=None)
        legs, _ = MuscleGroup.objects.get_or_create(name="Quadriceps")
        self.squat.primary_muscle_groups.add(legs)
        self.run = ActivityType.objects.create(name="Wrapped Run", owner=None)


class ComputeStatsTests(WrappedTestCase):
    def test_totals_count_completed_working_sets_of_that_year_only(self):
        _session(self.user, self.squat, [("100", 5), ("100", 5)], at=_at(2025, 3, 1),
                 warmups=[("60", 10)])
        _session(self.user, self.bench, [("80", 8)], at=_at(2025, 3, 2), minutes=30)
        _session(self.user, self.squat, [("100", 5)], at=_at(2024, 3, 1))  # other year
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 4, 1), complete=False)
        other = User.objects.create_user(username="other", password="s3cret-pass")
        _session(other, self.squat, [("200", 5)], at=_at(2025, 3, 1))

        stats = services.compute_stats(self.user, 2025)

        self.assertEqual(stats["workouts"], 2)
        self.assertEqual(stats["training_days"], 2)
        self.assertEqual(stats["sets"], 3)
        self.assertEqual(stats["reps"], 18)
        self.assertEqual(Decimal(stats["volume_kg"]), Decimal("1640"))  # 1000 + 640
        self.assertEqual(stats["duration_seconds"], 90 * 60)
        self.assertEqual(stats["top_exercises"][0]["name"], "Wrapped Squat")
        self.assertEqual(stats["top_exercises"][0]["sets"], 2)
        self.assertEqual(stats["top_muscle_groups"], [{"name": "Quadriceps", "sets": 2}])
        self.assertEqual(stats["heaviest_lift"]["name"], "Wrapped Squat")
        self.assertEqual(Decimal(stats["heaviest_lift"]["weight_kg"]), Decimal("100"))

    def test_year_follows_the_owners_timezone(self):
        helsinki = ZoneInfo("Europe/Helsinki")
        self.user.timezone = "Europe/Helsinki"
        self.user.save()
        # 23:30 on New Year's Eve in Helsinki is still 2025 there...
        _session(self.user, self.squat, [("100", 5)],
                 at=datetime(2025, 12, 31, 23, 30, tzinfo=helsinki))
        # ...and 00:30 on 1 January is 2026, though it's still 2025 in UTC.
        _session(self.user, self.squat, [("100", 5)],
                 at=datetime(2026, 1, 1, 0, 30, tzinfo=helsinki))

        self.assertEqual(services.compute_stats(self.user, 2025)["workouts"], 1)
        self.assertEqual(services.compute_stats(self.user, 2026)["workouts"], 1)

    def test_streaks(self):
        for day in (1, 2, 3, 10):
            _session(self.user, self.squat, [("100", 5)], at=_at(2025, 9, day))
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 9, 22))

        stats = services.compute_stats(self.user, 2025)

        self.assertEqual(stats["longest_streak_days"], 3)
        # 1-3 Sep is one ISO week (Mon 1 Sep), the 10th the next, then a gap.
        self.assertEqual(stats["longest_streak_weeks"], 2)
        self.assertEqual(stats["busiest_month"], {"month": 9, "workouts": 5})

    def test_history_keeps_the_name_the_exercise_had(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 2, 1))
        self.squat.name = "Renamed Squat"
        self.squat.save()

        stats = services.compute_stats(self.user, 2025)

        self.assertEqual(stats["top_exercises"][0]["name"], "Wrapped Squat")

    def test_strength_gain_from_first_to_best_day(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 1, 10))
        _session(self.user, self.squat, [("120", 5)], at=_at(2025, 6, 10))
        _session(self.user, self.squat, [("110", 5)], at=_at(2025, 11, 10))

        gains = services.compute_stats(self.user, 2025)["strength_gains"]

        self.assertEqual(len(gains), 1)
        self.assertEqual(gains[0]["name"], "Wrapped Squat")
        self.assertLess(Decimal(gains[0]["from_kg"]), Decimal(gains[0]["to_kg"]))

    def test_activities_and_previous_year(self):
        Activity.objects.create(user=self.user, activity_type=self.run, date=date(2025, 5, 1),
                                duration=timedelta(minutes=30), distance=Decimal("5000"))
        Activity.objects.create(user=self.user, activity_type=self.run, date=date(2025, 5, 3),
                                duration=timedelta(minutes=60), distance=Decimal("10000"))
        _session(self.user, self.squat, [("100", 5)], at=_at(2024, 5, 1))
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 2))

        stats = services.compute_stats(self.user, 2025)

        self.assertEqual(stats["activities"]["count"], 2)
        self.assertEqual(Decimal(stats["activities"]["distance_m"]), Decimal("15000"))
        self.assertEqual(stats["activities"]["top_types"][0]["name"], "Wrapped Run")
        self.assertEqual(stats["previous"]["workouts"], 1)
        presentation = services.present(stats, self.user)
        self.assertEqual(presentation.workouts_change_percent, 100)
        self.assertEqual(presentation.activity_distance.value, Decimal("15.0"))

    def test_no_previous_year_means_no_comparison(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        stats = services.compute_stats(self.user, 2025)
        self.assertIsNone(stats["previous"])
        self.assertIsNone(services.present(stats, self.user).workouts_change_percent)

    def test_presentation_uses_the_owners_units(self):
        self.user.unit_system = "imperial"
        self.user.save()
        _session(self.user, self.squat, [("100", 10)], at=_at(2025, 5, 1))

        presentation = services.present(services.compute_stats(self.user, 2025), self.user)

        self.assertEqual(presentation.volume.unit, "lb")
        self.assertEqual(presentation.volume.value, Decimal("2205"))


class AvailabilityTests(WrappedTestCase):
    def test_a_year_opens_on_1_december(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        with _today(date(2025, 11, 30)):
            self.assertEqual(services.available_years(self.user), [])
            self.assertEqual(services.upcoming_year(self.user), 2025)
        with _today(date(2025, 12, 1)):
            self.assertEqual(services.available_years(self.user), [2025])
            self.assertIsNone(services.upcoming_year(self.user))

    def test_years_without_data_have_no_wrapped(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2023, 5, 1))
        Activity.objects.create(user=self.user, activity_type=self.run, date=date(2025, 5, 1),
                                duration=timedelta(minutes=30))
        with _today(date(2026, 1, 5)):
            self.assertEqual(services.available_years(self.user), [2025, 2023])

    def test_dashboard_nudge_only_in_december(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        with _today(date(2025, 12, 8)):
            self.assertEqual(services.fresh_wrapped_year(self.user), 2025)
        with _today(date(2026, 1, 2)):
            self.assertIsNone(services.fresh_wrapped_year(self.user))


class SnapshotTests(WrappedTestCase):
    def test_running_year_is_live_and_not_stored(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        with _today(date(2025, 12, 10)):
            row, stats = services.get_wrapped(self.user, 2025)
            self.assertIsNone(row.finalized_at)
            self.assertIsNone(row.stats)
            _session(self.user, self.squat, [("100", 5)], at=_at(2025, 12, 9))
            _row, stats = services.get_wrapped(self.user, 2025)
        self.assertEqual(stats["workouts"], 2)

    def test_finished_year_is_frozen_and_later_edits_dont_change_it(self):
        session = _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 6, 1))
        with _today(date(2026, 1, 1)):
            row, stats = services.get_wrapped(self.user, 2025)
            self.assertIsNotNone(row.finalized_at)
            self.assertEqual(stats["workouts"], 2)

            session.delete()
            _row, stats = services.get_wrapped(self.user, 2025)
        self.assertEqual(stats["workouts"], 2)


class ImageTests(WrappedTestCase):
    def test_every_theme_renders_both_sizes(self):
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        Activity.objects.create(user=self.user, activity_type=self.run, date=date(2025, 5, 1),
                                duration=timedelta(minutes=30), distance=Decimal("5000"))
        presentation = services.present(services.compute_stats(self.user, 2025), self.user)
        for key in THEMES:
            for kind, size in (("story", wrapped_image.STORY_SIZE),
                               ("preview", wrapped_image.PREVIEW_SIZE)):
                with self.subTest(theme=key, kind=kind):
                    png = wrapped_image.render_png(
                        presentation, theme_key=key, display_name="lifter " * 20,
                        language="fi", kind=kind,
                    )
                    self.assertEqual(Image.open(io.BytesIO(png)).size, size)

    def test_activity_only_year_renders(self):
        Activity.objects.create(user=self.user, activity_type=self.run, date=date(2025, 5, 1),
                                duration=timedelta(minutes=30))
        presentation = services.present(services.compute_stats(self.user, 2025), self.user)
        png = wrapped_image.render_png(presentation, theme_key="paper", display_name="x",
                                       language="ru")
        self.assertTrue(png.startswith(b"\x89PNG"))


class ViewTests(WrappedTestCase):
    def setUp(self):
        super().setUp()
        _session(self.user, self.squat, [("100", 5)], at=_at(2025, 5, 1))
        self.client.force_login(self.user)
        patcher = _today(date(2025, 12, 5))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_list_and_detail(self):
        response = self.client.get(reverse("wrapped:list"))
        self.assertContains(response, reverse("wrapped:detail", args=[2025]))
        response = self.client.get(reverse("wrapped:detail", args=[2025]))
        self.assertContains(response, 'data-slide')
        self.assertContains(response, "Wrapped Squat")

    def test_year_without_data_or_not_yet_out_is_404(self):
        self.assertEqual(self.client.get(reverse("wrapped:detail", args=[2024])).status_code, 404)
        self.assertEqual(self.client.get(reverse("wrapped:detail", args=[2026])).status_code, 404)

    def test_another_users_year_is_not_reachable(self):
        other = User.objects.create_user(username="other", password="s3cret-pass")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("wrapped:detail", args=[2025])).status_code, 404)

    def test_theme(self):
        self.client.post(reverse("wrapped:theme", args=[2025]), {"theme": "ocean"})
        self.assertEqual(WrappedYear.objects.get(user=self.user, year=2025).theme, "ocean")
        self.client.post(reverse("wrapped:theme", args=[2025]), {"theme": "nope"})
        self.assertEqual(WrappedYear.objects.get(user=self.user, year=2025).theme, "ocean")

    def test_owner_image(self):
        response = self.client.get(reverse("wrapped:image", args=[2025]) + "?download=1")
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("attachment", response["Content-Disposition"])

    def test_public_link_lifecycle(self):
        self.client.post(reverse("wrapped:share", args=[2025]), {"action": "enable"})
        token = WrappedYear.objects.get(user=self.user, year=2025).share_token
        self.assertTrue(token)

        self.client.logout()
        response = self.client.get(reverse("wrapped:public", args=[token]))
        self.assertContains(response, "Wrapped Squat")
        self.assertContains(response, reverse("wrapped:public-image", args=[token]))
        image = self.client.get(reverse("wrapped:public-image", args=[token]) + "?kind=preview")
        self.assertEqual(Image.open(io.BytesIO(image.content)).size, wrapped_image.PREVIEW_SIZE)

        self.client.force_login(self.user)
        self.client.post(reverse("wrapped:share", args=[2025]), {"action": "disable"})
        self.client.logout()
        self.assertEqual(self.client.get(reverse("wrapped:public", args=[token])).status_code, 404)

        self.client.force_login(self.user)
        self.client.post(reverse("wrapped:share", args=[2025]), {"action": "enable"})
        new_token = WrappedYear.objects.get(user=self.user, year=2025).share_token
        self.assertNotEqual(token, new_token)

    def test_enabling_twice_keeps_the_link(self):
        self.client.post(reverse("wrapped:share", args=[2025]), {"action": "enable"})
        token = WrappedYear.objects.get(user=self.user, year=2025).share_token
        self.client.post(reverse("wrapped:share", args=[2025]), {"action": "enable"})
        self.assertEqual(WrappedYear.objects.get(user=self.user, year=2025).share_token, token)

    def test_public_link_needs_a_real_token(self):
        self.assertEqual(self.client.get(reverse("wrapped:public", args=["nope"])).status_code, 404)

    def test_public_link_dies_with_a_deactivated_account(self):
        row = WrappedYear.objects.create(user=self.user, year=2025, share_token="tok")
        self.user.is_active = False
        self.user.save()
        self.assertIsNone(services.shared_wrapped(row.share_token))

    def test_dashboard_nudge(self):
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, reverse("wrapped:detail", args=[2025]))

    def test_data_export_includes_wrapped(self):
        from apps.accounts.services import export_account_data

        WrappedYear.objects.create(user=self.user, year=2025)
        self.assertEqual(len(export_account_data(self.user)["wrapped_years"]), 1)
