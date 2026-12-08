"""The Wrapped share image - docs/WRAPPED.md "Sharing".

Drawn with Pillow (already a dependency for exercise images), so no
headless browser is needed: `story` is a 1080x1920 phone-story card for
downloading and posting, `preview` a 1200x630 card used as the public
link's Open Graph image, the size link unfurlers (WhatsApp, Slack,
Discord, ...) expect.

Text is drawn in the Wrapped owner's language, whoever fetches the image
- it's their card. Fonts: DejaVu Sans from the Docker image
(`fonts-dejavu-core`, covers Cyrillic for Russian) and Pillow's built-in
font as the fallback when it's missing, e.g. outside Docker.
"""

import io
from functools import cache

from django.utils import translation
from django.utils.formats import number_format
from django.utils.translation import gettext, ngettext
from PIL import Image, ImageDraw, ImageFont

from .themes import get_theme

STORY_SIZE = (1080, 1920)
PREVIEW_SIZE = (1200, 630)

_FONT_FILES = {
    True: (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ),
    False: (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "DejaVuSans.ttf",
    ),
}


@cache
def _font(size, bold=False):
    for path in _FONT_FILES[bold]:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _hex(color, alpha=255):
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def _fmt(value):
    return number_format(value, force_grouping=True)


def _background(size, theme):
    top = Image.new("RGBA", size, _hex(theme.bg_top))
    bottom = Image.new("RGBA", size, _hex(theme.bg_bottom))
    mask = Image.linear_gradient("L").resize(size)
    image = Image.composite(bottom, top, mask)

    # Two soft circles in the theme's accents - decoration only.
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    width, height = size
    radius = int(width * 0.55)
    draw.ellipse(
        (width - radius, -radius // 2, width + radius, radius + radius // 2),
        fill=_hex(theme.accent, 38),
    )
    draw.ellipse(
        (-radius, height - radius, radius, height + radius // 2),
        fill=_hex(theme.accent_2, 30),
    )
    return Image.alpha_composite(image, overlay)


def _fit(draw, text, max_width, size, bold=True, min_size=18):
    """The largest font up to `size` that fits `text` in `max_width`,
    ellipsizing as a last resort so a long exercise name never spills
    out of its tile."""
    while size > min_size:
        font = _font(size, bold)
        if draw.textlength(text, font=font) <= max_width:
            return text, font
        size -= 4
    font = _font(min_size, bold)
    while text and draw.textlength(text + "...", font=font) > max_width:
        text = text[:-1]
    return (text + "..." if text else text), font


def _text(draw, xy, text, max_width, size, color, bold=True, anchor="la"):
    text, font = _fit(draw, text, max_width, size, bold=bold)
    draw.text(xy, text, font=font, fill=color, anchor=anchor)


def _shared_size(draw, texts, max_width, size, bold, min_size=18):
    """One font size for a whole set of tiles - the largest at which every
    text fits - so neighbouring tiles don't end up in different sizes."""
    for text in texts:
        _fitted, font = _fit(draw, text, max_width, size, bold=bold, min_size=min_size)
        size = min(size, int(font.size))
    return size


def _wrap(draw, text, max_width, font, max_lines=2):
    """Greedy word wrap into at most `max_lines`, the last one ellipsized
    if the text still doesn't fit - long labels in narrow tiles (Russian,
    Finnish compounds) wrap instead of shrinking to nothing."""
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    if len(lines) > max_lines:
        lines = lines[: max_lines - 1] + [" ".join(lines[max_lines - 1 :])]
    last = lines[-1]
    if draw.textlength(last, font=font) > max_width:
        while last and draw.textlength(last + "...", font=font) > max_width:
            last = last[:-1]
        lines[-1] = last + "..."
    return lines


def _grid(image, tiles, theme, *, left, top, width, tile_h, gap, label_size, value_size,
          columns=2, padding=40):
    """A grid of (label, value) tiles in shared font sizes; an odd last
    tile takes the whole row. Returns the y just below the grid."""
    if not tiles:
        return top
    draw = ImageDraw.Draw(image)
    tile_w = (width - gap * (columns - 1)) // columns
    inner = tile_w - 2 * padding
    label_size = _shared_size(
        draw, [t[0] for t in tiles], inner, label_size, False, min_size=int(label_size * 0.8)
    )
    value_size = _shared_size(draw, [t[1] for t in tiles], inner, value_size, True)
    label_font = _font(label_size)

    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shapes = ImageDraw.Draw(overlay)
    placed = []
    for index, tile in enumerate(tiles):
        row, column = divmod(index, columns)
        x = left + column * (tile_w + gap)
        y = top + row * (tile_h + gap)
        w = tile_w
        if columns > 1 and index == len(tiles) - 1 and column == 0:
            w = width
        placed.append((tile, x, y, w))
        shapes.rounded_rectangle((x, y, x + w, y + tile_h), radius=32, fill=_hex(theme.tile, 28))
    image.alpha_composite(overlay)

    draw = ImageDraw.Draw(image)
    for (label, value), x, y, w in placed:
        text_y = y + padding - 6
        for line in _wrap(draw, label, w - 2 * padding, label_font):
            draw.text((x + padding, text_y), line, font=label_font, fill=_hex(theme.muted))
            text_y += int(label_size * 1.2)
        _text(draw, (x + padding, text_y + 14), value, w - 2 * padding, value_size,
              _hex(theme.accent))
    rows = -(-len(tiles) // columns)
    return top + rows * (tile_h + gap)


def _figures(presentation):
    """The tiles under the headline number, best figures first: gym totals
    when there were workouts, activity totals otherwise (without repeating
    the activity count the headline already shows)."""
    p = presentation
    tiles = []
    if p.has_gym:
        tiles.append((gettext("Hours trained"), _fmt(p.hours)))
        tiles.append((gettext("Weight lifted"), f"{_fmt(p.volume.value)} {p.volume.unit}"))
        tiles.append((gettext("Personal records"), _fmt(p.prs)))
        tiles.append(
            (
                gettext("Longest streak"),
                ngettext("%(counter)s week", "%(counter)s weeks", p.longest_streak_weeks)
                % {"counter": _fmt(p.longest_streak_weeks)},
            )
        )
    if p.has_activities:
        if p.has_gym:
            tiles.append((gettext("Activities"), _fmt(p.activity_count)))
        tiles.append((gettext("Activity hours"), _fmt(p.activity_hours)))
        if p.activity_distance:
            tiles.append(
                (
                    gettext("Distance"),
                    f"{_fmt(p.activity_distance.value)} {p.activity_distance.unit}",
                )
            )
    return tiles[:4]


def _headline(presentation):
    p = presentation
    if p.has_gym:
        return _fmt(p.workouts), ngettext("workout", "workouts", p.workouts)
    return _fmt(p.activity_count), ngettext("activity", "activities", p.activity_count)


def _comparison(presentation):
    p = presentation
    if p.workouts_change_percent is None or not p.has_gym:
        return None
    change = p.workouts_change_percent
    sign = "+" if change > 0 else ""
    return gettext("%(change)s%% workouts vs %(year)s") % {
        "change": f"{sign}{change}",
        "year": p.previous_year,
    }


def _story(presentation, theme, display_name):
    p = presentation
    width, height = STORY_SIZE
    image = _background(STORY_SIZE, theme)
    draw = ImageDraw.Draw(image)
    margin = 90
    inner = width - 2 * margin

    _text(draw, (margin, 120), "IRONSTACK WRAPPED", inner, 40, _hex(theme.accent_2))
    _text(draw, (margin - 8, 170), str(p.year), inner, 250, _hex(theme.accent))
    _text(draw, (margin, 460), display_name, inner, 48, _hex(theme.text), bold=False)

    number, label = _headline(p)
    _text(draw, (margin - 6, 570), number, inner, 210, _hex(theme.text))
    _text(draw, (margin, 810), label, inner, 56, _hex(theme.muted), bold=False)

    tiles = _figures(p)
    favorite = None
    if p.top_exercises:
        favorite = (gettext("Favorite exercise"), gettext(p.top_exercises[0].name))
    elif p.top_activity_types:
        favorite = (gettext("Favorite activity"), gettext(p.top_activity_types[0].name))

    y = _grid(image, tiles, theme, left=margin, top=930, width=inner, tile_h=200, gap=32,
              label_size=34, value_size=64)
    if favorite:
        y = _grid(image, [favorite], theme, left=margin, top=y, width=inner, tile_h=200,
                  gap=32, label_size=34, value_size=64, columns=1)

    draw = ImageDraw.Draw(image)
    comparison = _comparison(p)
    if comparison:
        _text(draw, (width // 2, y + 30), comparison, inner, 46, _hex(theme.accent_2),
              anchor="ma")

    _text(draw, (width // 2, height - 90), "IronStack", inner, 36, _hex(theme.muted),
          anchor="ma")
    return image


def _preview(presentation, theme, display_name):
    p = presentation
    width, height = PREVIEW_SIZE
    image = _background(PREVIEW_SIZE, theme)
    draw = ImageDraw.Draw(image)
    margin = 60
    left_w = 470

    _text(draw, (margin, 70), "IRONSTACK WRAPPED", left_w, 30, _hex(theme.accent_2))
    _text(draw, (margin - 6, 110), str(p.year), left_w, 170, _hex(theme.accent))
    _text(draw, (margin, 310), display_name, left_w, 36, _hex(theme.text), bold=False)
    number, label = _headline(p)
    _text(draw, (margin, 390), number, left_w, 110, _hex(theme.text))
    _text(draw, (margin, 520), label, left_w, 40, _hex(theme.muted), bold=False)

    grid_left = margin + left_w + 30
    _grid(image, _figures(p), theme, left=grid_left, top=85, width=width - margin - grid_left,
          tile_h=210, gap=24, label_size=28, value_size=56, padding=28)
    return image


def render_png(presentation, *, theme_key, display_name, language, kind="story"):
    """PNG bytes of `presentation` in the given theme. `kind` is "story"
    or "preview"."""
    theme = get_theme(theme_key)
    with translation.override(language):
        draw = _preview if kind == "preview" else _story
        image = draw(presentation, theme, display_name).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
