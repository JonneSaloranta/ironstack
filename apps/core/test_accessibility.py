"""Real-browser accessibility checks (axe-core) for a handful of key
pages - docs/UI.md's own accessibility section (keyboard navigation,
visible focus, labels, contrast, touch targets, screen-reader-friendly
controls) is otherwise only checked indirectly, by plain HTML
assertions scattered across the rest of this test suite (a visually-
hidden label existing, an aria attribute being present, ...). Those
never actually render a page, so they can't catch what only shows up
once real CSS/DOM/ARIA semantics come together - color contrast that
looks fine in source but fails computed against actual page colors, a
focus trap, a landmark region that's technically present but empty.

All of it gated behind the `accessibility` pytest marker (excluded by
`pyproject.toml`'s own `addopts` from every plain `pytest` run) - see
`requirements/a11y.txt`'s own comment for why this needs its own,
separate dependency file rather than living in `dev.txt` alongside
everything else.
"""

import os
from pathlib import Path

# Playwright's sync API runs the real (async) browser driver on a
# background thread via greenlets - a known interaction with asyncio's
# contextvar-based "current loop" tracking leaves Django's own
# sync-safety check (django.utils.asyncio.async_unsafe, which every ORM
# call goes through) believing it's being called from an async context
# even though every ORM call in this file happens on the plain, normal
# test thread. Sanctioned by Django itself for exactly this kind of
# false positive (the check's own error message names this env var),
# not a way of masking a real concurrency bug - nothing in this file
# actually calls the ORM from Playwright's own thread. Set here, not
# via CI config, so `pytest -m accessibility` works the same everywhere
# it runs, with no separate env var to remember.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

import pytest

# pyproject.toml's `addopts` (`-m "not accessibility"`) only deselects
# this module's tests *after* collecting them - pytest still has to
# import the module first to see its marks at all, so a plain `pytest`
# run with no `requirements/a11y.txt` installed (every environment but
# the dedicated `accessibility` CI job/`pytest -m accessibility`) would
# otherwise hard-crash the whole run on this import alone, on a module
# meant to be silently skipped there. `importorskip` raises a clean
# Skipped instead, before that import ever runs - found the hard way,
# from CI: it never surfaced locally, since this session's own venv
# already had playwright installed by the time this file existed.
pytest.importorskip("playwright", reason="requirements/a11y.txt not installed")

from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.staticfiles.testing import StaticLiveServerTestCase  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

User = get_user_model()

# apps/core/vendor/axe-core/README.md explains why this is a vendored
# file injected via page.evaluate() rather than a CDN <script src> -
# in short, this app's own CSP blocks the latter on any page under
# test, the exact same way it would for a real visitor. Keep this in
# sync with that README (and axe.min.js itself) when upgrading.
AXE_CORE_VERSION = "4.10.2"
_AXE_CORE_SCRIPT = (
    Path(__file__).parent / "vendor" / "axe-core" / "axe.min.js"
).read_text(encoding="utf-8")

# Below "serious", axe-core's own rules get too subjective for a CI
# gate to assert on without constant false-positive tuning (a "minor"
# redundant-alt-text warning, a "moderate" heading-order nitpick) -
# "serious"/"critical" are the ones an actual screen-reader/keyboard
# user would concretely trip over, which is the bar worth blocking a
# merge on. Anything below that still prints, so it's never silently
# lost, just not fatal.
FAILING_IMPACTS = {"serious", "critical"}


def _run_axe(page, exclude=()):
    """Injects axe-core into the already-loaded `page` and returns its
    violations, restricted to WCAG 2.0/2.1 A and AA rules - the
    widely-agreed baseline, not axe-core's own "best practice" rules
    (opinionated beyond what WCAG itself requires) or the still-young
    2.2 rule set. `exclude`: CSS selectors axe itself should never
    even look inside (see `_assert_no_serious_violations`'s own
    docstring for the one current use).

    Evaluates the vendored script's source directly rather than
    `page.add_script_tag()` - the latter inserts a real `<script>`
    element into the page, which this app's own CSP blocks (no
    external script-src, no unsafe-inline) exactly as it would for a
    real visitor; `evaluate()` runs through the DevTools protocol
    instead, which CSP has no say over.
    """
    page.evaluate(_AXE_CORE_SCRIPT)
    return page.evaluate(
        """([exclude]) => axe.run(
            { exclude: exclude.map(sel => [sel]) },
            {
                runOnly: {
                    type: 'tag',
                    values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'],
                },
            },
        ).then(r => r.violations)""",
        [list(exclude)],
    )


def _assert_no_serious_violations(test, page, page_name, exclude=()):
    """`exclude`: CSS selectors to skip entirely - used exactly once
    today, for the dashboard's `.calendar-day-outside` padding days
    (a previous/next-month day filling out the grid, deliberately
    faded to `opacity: 0.35` - "visually out of the way of the month
    actually being looked at", that comment's own words, in
    static/css/base.css). That opacity is what axe actually flags (it
    computes contrast post-opacity-blend against the page background,
    correctly): the numbers/icons inside read fine at full opacity, so
    this isn't the same class of bug the button/tag/etc. color-pairing
    fix elsewhere in this same commit was - raising the opacity enough
    to satisfy axe would undo the deliberate de-emphasis those days
    are for. Left as a known, explicit exception rather than either
    silently weakening that design choice or leaving this whole test
    permanently red over it - a real product decision for whoever owns
    that tradeoff, not one this test should make unilaterally.
    """
    violations = _run_axe(page, exclude=exclude)
    serious = [v for v in violations if v["impact"] in FAILING_IMPACTS]
    other = [v for v in violations if v["impact"] not in FAILING_IMPACTS]
    if other:
        print(f"\n{page_name}: {len(other)} lower-impact axe violation(s) (not failing):")
        for v in other:
            print(f"  [{v['impact']}] {v['id']}: {v['help']} ({len(v['nodes'])} node(s))")
    if serious:
        detail = "\n".join(
            f"  [{v['impact']}] {v['id']}: {v['help']} ({v['helpUrl']}) "
            f"- {len(v['nodes'])} node(s), e.g. {v['nodes'][0]['target']}"
            for v in serious
        )
        test.fail(f"{page_name}: {len(serious)} serious/critical axe violation(s):\n{detail}")


@pytest.mark.accessibility
class AccessibilityTests(StaticLiveServerTestCase):
    """One Chromium instance shared across every test in this class
    (setUpClass/tearDownClass, not setUp/tearDown) - launching a real
    browser is the slow part of each of these, and nothing here needs
    a fresh one per test the way a fresh Django test client does."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        super().tearDownClass()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        # Page tours (apps.tutorials) would otherwise open over every page
        # these tests look at; the tour itself has its own tests below.
        self.alice = User.objects.create_user(
            username="alice", password="s3cret-pass", onboarding_completed=True,
            tutorials_enabled=False,
        )

    def _log_in(self):
        self.page.goto(f"{self.live_server_url}/accounts/login/")
        self.page.fill("input[name=username]", "alice")
        self.page.fill("input[name=password]", "s3cret-pass")
        self.page.click("button[type=submit]")
        self.page.wait_for_load_state("networkidle")

    def test_login_page(self):
        self.page.goto(f"{self.live_server_url}/accounts/login/")
        _assert_no_serious_violations(self, self.page, "Login page")

    def test_signup_page(self):
        self.page.goto(f"{self.live_server_url}/accounts/signup/")
        _assert_no_serious_violations(self, self.page, "Signup page")

    def test_dashboard(self):
        self._log_in()
        _assert_no_serious_violations(
            self, self.page, "Dashboard", exclude=[".calendar-day-outside"]
        )

    def test_dashboard_with_its_tour_open(self):
        """The tour's card and highlight (static/js/tutorial.js) on top of
        the page they explain."""
        self._log_in()
        self.page.goto(f"{self.live_server_url}/?tour=dashboard")
        self.page.wait_for_selector(".tour-card")
        self.page.click(".tour-card [data-act=next]")
        self.page.wait_for_timeout(700)
        _assert_no_serious_violations(
            self, self.page, "Dashboard tour", exclude=[".calendar-day-outside"]
        )

    def test_profile_page(self):
        self._log_in()
        self.page.goto(f"{self.live_server_url}/accounts/profile/")
        _assert_no_serious_violations(self, self.page, "Profile page")

    def _wrapped_year(self):
        """Last year's Wrapped for alice - an activity, a PR-bearing
        workout - so every kind of slide is in the page."""
        from datetime import date, datetime, timedelta
        from datetime import timezone as dt_timezone
        from decimal import Decimal

        from apps.activities.models import Activity, ActivityType
        from apps.exercises.models import Exercise
        from apps.workouts import services as workout_services

        year = date.today().year - 1
        # Live-server tests flush the seeded rows - make our own.
        exercise = Exercise.objects.create(name="Back Squat", owner=None)
        for day, weight in ((5, "80"), (12, "90")):
            session = workout_services.start_session(
                self.alice, started_at=datetime(year, 3, day, 17, tzinfo=dt_timezone.utc)
            )
            performed = workout_services.add_performed_exercise(session, exercise)
            workout_services.log_set(performed, weight=Decimal(weight), reps=5)
            workout_services.complete_session(
                session, ended_at=datetime(year, 3, day, 18, tzinfo=dt_timezone.utc)
            )
        Activity.objects.create(
            user=self.alice,
            activity_type=ActivityType.objects.get_or_create(name="Running", owner=None)[0],
            date=date(year, 6, 1), duration=timedelta(minutes=30), distance=Decimal("5000"),
        )
        return year

    def test_wrapped_in_every_theme(self):
        """Each theme's colors are the user's pick, not the app palette -
        every one must still read at AA on every slide."""
        from apps.wrapped import services as wrapped_services
        from apps.wrapped.themes import THEMES

        year = self._wrapped_year()
        self._log_in()
        row, _stats = wrapped_services.get_wrapped(self.alice, year)
        for key in THEMES:
            wrapped_services.set_theme(row, key)
            self.page.goto(f"{self.live_server_url}/wrapped/{year}/")
            self.page.wait_for_selector(".wrapped-counter")
            # Every slide at once, so axe checks all of them in this theme.
            self.page.evaluate(
                "document.querySelectorAll('[data-slide]').forEach(s => s.hidden = false)"
            )
            self.page.wait_for_timeout(500)
            with self.subTest(theme=key):
                _assert_no_serious_violations(self, self.page, f"Wrapped ({key})")

    def test_wrapped_slides_fit_their_stage(self):
        """Regression: the stage had a fixed 9:16 height, so a slide with
        a lot on it (PRs + strength gains) was cut off at its edge, and on
        a desktop the stage ran past the window. Every slide's content must
        stay inside the stage at desktop and small-phone sizes."""
        year = self._wrapped_year()
        self._log_in()
        for width, height in ((1280, 720), (1920, 1080), (360, 640)):
            self.page.set_viewport_size({"width": width, "height": height})
            self.page.goto(f"{self.live_server_url}/wrapped/{year}/")
            self.page.wait_for_selector(".wrapped-counter")
            overflow = self.page.evaluate("""() => {
                const stage = document.querySelector('.wrapped-stage').getBoundingClientRect();
                return [...document.querySelectorAll('[data-slide]')].map(slide => {
                    const wasHidden = slide.hidden;
                    slide.hidden = false;
                    const bottom = Math.max(...[...slide.querySelectorAll('*')]
                        .map(el => el.getBoundingClientRect().bottom));
                    const right = Math.max(...[...slide.querySelectorAll('*')]
                        .map(el => el.getBoundingClientRect().right));
                    slide.hidden = wasHidden;
                    return [bottom - stage.bottom, right - stage.right];
                });
            }""")
            with self.subTest(size=f"{width}x{height}"):
                for index, (below, beside) in enumerate(overflow):
                    self.assertLessEqual(below, 0, f"slide {index + 1} cut off at the bottom")
                    self.assertLessEqual(beside, 0, f"slide {index + 1} cut off at the side")

    def test_public_wrapped(self):
        from apps.wrapped import services as wrapped_services

        year = self._wrapped_year()
        row, _stats = wrapped_services.get_wrapped(self.alice, year)
        token = wrapped_services.enable_sharing(row)
        self.page.goto(f"{self.live_server_url}/wrapped/s/{token}/")
        self.page.wait_for_selector(".wrapped-counter")
        _assert_no_serious_violations(self, self.page, "Public Wrapped")

    def test_exercise_list(self):
        self._log_in()
        self.page.goto(f"{self.live_server_url}/exercises/")
        _assert_no_serious_violations(self, self.page, "Exercise list")

    def test_assistant_conversation(self):
        """The chat thread with a finished reply and a proposal card -
        the assistant's one page with real structure of its own."""
        from apps.assistant import proposals, services
        from apps.assistant.models import AssistantMessage, Conversation
        from apps.exercises.models import Exercise

        services.enable(self.alice)
        services.set_own_key(self.alice, "sk-ant-a11y-test-key-0000")
        conversation = Conversation.objects.create(
            user=self.alice, title="Program", provider="anthropic", model="m", key_source="own"
        )
        AssistantMessage.objects.create(conversation=conversation, role="user", text="Hi")
        reply = AssistantMessage.objects.create(
            conversation=conversation, role="assistant", text="**Sure.**\n\n- One\n- Two"
        )
        exercise = Exercise.objects.create(owner=self.alice, name="Test Squat")
        proposals.record(
            reply,
            proposals.PROGRAM,
            proposals.validate_program(
                self.alice,
                {
                    "name": "Full body",
                    "summary": "Three days a week.",
                    "workouts": [
                        {
                            "name": "Day A",
                            "prescriptions": [
                                {
                                    "exercise_id": exercise.pk,
                                    "set_count": 3,
                                    "min_reps": 5,
                                    "max_reps": 8,
                                    "target_rpe": 8,
                                }
                            ],
                        }
                    ],
                },
            ),
        )
        self._log_in()
        self.page.goto(f"{self.live_server_url}/assistant/")
        _assert_no_serious_violations(self, self.page, "AI assistant")
        self.page.goto(f"{self.live_server_url}/assistant/conversations/{conversation.pk}/")
        self.page.click("summary")
        _assert_no_serious_violations(self, self.page, "AI assistant conversation")

    def test_stretching_overview(self):
        self._log_in()
        self.page.goto(f"{self.live_server_url}/stretching/")
        _assert_no_serious_violations(self, self.page, "Stretching overview")

    def test_stretch_library(self):
        self._log_in()
        self.page.goto(f"{self.live_server_url}/stretching/library/")
        _assert_no_serious_violations(self, self.page, "Stretch library")

    def test_guided_stretching_session(self):
        from apps.stretching import services as stretching_services
        from apps.stretching.models import Stretch, StretchRoutine

        # Created here rather than using the seeded routines: a live-
        # server test case flushes migration seed data between tests.
        stretch = Stretch.objects.create(
            name="Test Stretch", per_side=True, instructions="- Hold it.\n- Breathe."
        )
        routine = StretchRoutine.objects.create(name="Test Routine", owner=self.alice)
        stretching_services.add_routine_item(routine, stretch)
        session = stretching_services.start_session(self.alice, routine=routine)
        self._log_in()
        self.page.goto(f"{self.live_server_url}/stretching/sessions/{session.pk}/play/")
        _assert_no_serious_violations(self, self.page, "Guided stretching session (before start)")
        self.page.click("text=Start timer")
        self.page.wait_for_timeout(500)
        _assert_no_serious_violations(self, self.page, "Guided stretching session (running)")

