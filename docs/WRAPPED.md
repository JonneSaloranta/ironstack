# Wrapped

A user's year in training as a short set of story slides, plus a picture
and an optional public link to share it with. Lives in `apps/wrapped`.

## When a Wrapped exists

- A year has a Wrapped if the user completed at least one workout or
  logged at least one activity in it.
- It opens on **1 December** of that year
  (`services.RELEASE_MONTH`/`RELEASE_DAY`). Before that, Profile -> Wrapped
  says when it opens; the detail page is a 404.
- "Year" and "today" are always in the **owner's** timezone
  (`User.timezone`), never the request's, so a visitor opening the public
  link from another timezone sees the same thing as the owner. A workout at
  23:30 on New Year's Eve in Helsinki belongs to the old year even though
  it's already the new year in UTC.
- Past years are available as soon as the feature exists: every year with
  data shows up in the list (backfilled from history), not just the years
  after it shipped.
- During December the dashboard shows a "Your <year> Wrapped is here" card
  (`services.fresh_wrapped_year`). All years stay reachable from
  Profile -> Wrapped.

## Live, then frozen

Workout history must stay trustworthy (CLAUDE.md), and so must a Wrapped
that may already be posted somewhere:

- While the year is still running (i.e. in December), the figures are
  **computed live** on every view, so a workout on the 20th still counts.
  The detail page says "Updates until the year ends". Nothing is stored.
- On the first view after the year has ended, `get_wrapped` computes the
  figures once more and **freezes** them into `WrappedYear.stats`
  (`finalized_at` set). From then on nothing recomputes them: editing or
  deleting an old workout, renaming an exercise or changing the unit
  system doesn't rewrite a past Wrapped.
- The snapshot holds **canonical units** (kg, meters, seconds) as
  JSON-safe values; `present()` converts to the owner's display unit at
  render time, so the stored data never depends on a preference.
  `stats["version"]` (`STATS_VERSION`) marks the shape, in case a later
  version adds figures and has to tell old snapshots apart.

## What's counted

`services.compute_stats(user, year)` - same rules as the rest of analytics:

| Figure | Rule |
|---|---|
| workouts, training days, hours | completed sessions started in the year; hours from `ended_at - started_at` |
| volume, sets, reps | working sets (warmups excluded, failed sets included - the work happened) |
| top exercises | by working sets; the name the exercise had when it was logged (`PerformedExercise.exercise_name`) |
| top muscle groups | by working sets, primary muscle groups |
| longest streak | consecutive days, and consecutive ISO weeks, with a workout |
| busiest month, favorite weekday | by completed workouts |
| heaviest lift | heaviest non-warmup, non-failed set |
| PRs | `PersonalRecord` rows achieved in the year, and in how many exercises |
| strength gains | per exercise: best estimated 1RM of its first training day vs. its best day, top 3 by kg gained (needs two days) |
| activities | count, time, distance, top activity types |
| vs. last year | workouts, volume, time and activity count of the year before - `None` if it had no data |

Slides that would say nothing are left out (no gym slides for a year of
only runs, no PR slide without PRs, no comparison without a previous year).

## Sharing

Two ways, both owner-controlled:

- **Image** (`image.py`) - drawn with Pillow, no headless browser. `story`
  is 1080x1920 (phone stories), `preview` 1200x630 (the public link's Open
  Graph image). The detail page offers Download, and on browsers that can
  share files (phones) a Share button that opens the native share sheet
  with the PNG itself. The image is always in the **owner's** language and
  units, whoever requests it. Fonts: DejaVu Sans from the Docker image
  (`fonts-dejavu-core`, covers Cyrillic); outside Docker Pillow's built-in
  font is the fallback.
- **Public link** - off by default. "Create public link" sets
  `WrappedYear.share_token` (`secrets.token_urlsafe(24)`); the link
  `/wrapped/s/<token>/` shows the slides to anyone, without the app shell or
  anything else of the owner's, and unfurls with the preview image
  (`og:image`, `twitter:card=summary_large_image`). "Turn off link" clears
  the token: the old link 404s for good, and turning it on again makes a new
  one. A link also stops working if the account is deactivated or deleted.
  The page's `robots` tag follows the instance's SEO setting like every
  other page (noindex by default).

The public page shows only `User.public_display_name()` - the username,
plus the first name only if the user allows showing it to others.

## Themes

`themes.py` holds the looks a Wrapped can be shown in (Neon, Sunset, Ocean,
Forest, Gold, Mono, Paper). One table drives both renderers: the slides get
the theme as `--wrapped-*` CSS custom properties on `.wrapped-stage`, and
the PNG is painted from the same colors, so the downloaded picture matches
the slides. The choice is per Wrapped (`WrappedYear.theme`), picked on the
detail page. These are separate from the app's own UI themes - louder,
because they're meant to be posted elsewhere.

Adding a theme: one `WrappedTheme` entry plus its label's translations. The
stored value is the key, so it's never a schema change; never rename or
remove a shipped key (an unknown key falls back to `DEFAULT_THEME`).

## Pieces

| Piece | Where |
|---|---|
| Model | `WrappedYear` (user, year, stats, finalized_at, theme, share_token) |
| Figures, availability, snapshot, sharing | `apps/wrapped/services.py` |
| Share image | `apps/wrapped/image.py` |
| Themes | `apps/wrapped/themes.py` |
| Pages | `wrapped:list`, `wrapped:detail`, `wrapped:public` (+ `theme`, `share`, `image`, `public-image`) |
| Templates | `templates/wrapped/` - `_slides.html` is shared by the owner's and the public page |
| Slides/share JS | `static/js/wrapped-slides.js` (manual only - the slides never auto-advance, WCAG 2.2.2) |
| Tours | `wrapped` (list), `wrapped-year` (a year's page) in `apps/tutorials/tours.py` |

Data export includes the user's `WrappedYear` rows; deleting the account
deletes them (and with them every public link).
