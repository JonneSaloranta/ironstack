from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel

from .themes import DEFAULT_THEME, THEME_CHOICES


class WrappedYear(TimeStampedModel):
    """One user's Wrapped for one calendar year - docs/WRAPPED.md.

    The figures themselves aren't stored while the year is still running:
    during December the Wrapped is computed live, so a workout logged on
    the 20th still counts. Once the year is over (in the user's own
    timezone) the first view freezes them into `stats` and sets
    `finalized_at`, and from then on nothing recomputes them - editing or
    deleting an old workout later doesn't rewrite a Wrapped that may
    already have been shared (CLAUDE.md: history must stay trustworthy).

    The row also holds what the user chose about it: the `theme` its
    slides and share image use, and `share_token` - set only while the
    public link is on; turning sharing off clears it, so an old link
    stops working for good and turning it back on makes a new one.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="wrapped_years", on_delete=models.CASCADE
    )
    year = models.PositiveSmallIntegerField()
    # Canonical units (kg, meters, seconds) as JSON-safe values - see
    # apps.wrapped.services.compute_stats for the shape.
    stats = models.JSONField(null=True, blank=True)
    finalized_at = models.DateTimeField(null=True, blank=True)
    theme = models.CharField(max_length=20, choices=THEME_CHOICES, default=DEFAULT_THEME)
    share_token = models.CharField(max_length=64, unique=True, null=True, blank=True)

    class Meta:
        ordering = ["-year"]
        constraints = [
            models.UniqueConstraint(fields=["user", "year"], name="unique_wrapped_year_per_user"),
        ]

    def __str__(self):
        return f"{self.user} {self.year}"
