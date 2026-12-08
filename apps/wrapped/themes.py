"""The looks a Wrapped can be shown in - docs/WRAPPED.md "Themes".

One table read by both renderers: the slides in the browser get these as
CSS custom properties on their container, and apps.wrapped.image paints
the share PNG from the same values, so the picture you download looks
like the slides you just watched. Separate from the app's own UI themes
(apps.accounts.models.Theme): a Wrapped is something you post somewhere
else, so its palettes are louder than anything that has to sit behind a
workout log every day.

Adding a theme is one entry here plus its label translations - the
stored value is just the key, so it's never a schema change. Never
rename or remove a shipped key: WrappedYear.theme points at it (an
unknown key falls back to DEFAULT_THEME rather than breaking).
"""

from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class WrappedTheme:
    key: str
    label: str
    # Background gradient, top to bottom.
    bg_top: str
    bg_bottom: str
    # Big numbers and headings.
    accent: str
    # Small eyebrow labels and decorative shapes.
    accent_2: str
    text: str
    muted: str
    # Translucent tile behind each figure - white on dark themes, black
    # on the light one, so a tile stays visible on either.
    tile: str


THEMES = {
    theme.key: theme
    for theme in (
        WrappedTheme(
            key="neon",
            label=_("Neon"),
            bg_top="#1b0f3b",
            bg_bottom="#4a1361",
            accent="#ff5ad9",
            accent_2="#4fe3ff",
            text="#ffffff",
            muted="#ddd0f2",
            tile="#ffffff",
        ),
        WrappedTheme(
            key="sunset",
            label=_("Sunset"),
            bg_top="#2b0d14",
            bg_bottom="#9a3412",
            accent="#ffd166",
            accent_2="#ff9a76",
            text="#ffffff",
            muted="#ffe4d6",
            tile="#ffffff",
        ),
        WrappedTheme(
            key="ocean",
            label=_("Ocean"),
            bg_top="#04152d",
            bg_bottom="#0b4f6c",
            accent="#3ee6c1",
            accent_2="#8fd0ff",
            text="#ffffff",
            muted="#d2e9f6",
            tile="#ffffff",
        ),
        WrappedTheme(
            key="forest",
            label=_("Forest"),
            bg_top="#0c1d13",
            bg_bottom="#2c5536",
            accent="#c8f36b",
            accent_2="#9be3a1",
            text="#ffffff",
            muted="#dcecd8",
            tile="#ffffff",
        ),
        WrappedTheme(
            key="gold",
            label=_("Gold"),
            bg_top="#121009",
            bg_bottom="#3b2f12",
            accent="#f6c945",
            accent_2="#f0a44b",
            text="#fffaf0",
            muted="#ece2c7",
            tile="#ffffff",
        ),
        WrappedTheme(
            key="mono",
            label=_("Mono"),
            bg_top="#0a0a0a",
            bg_bottom="#2a2a2a",
            accent="#ffffff",
            accent_2="#bdbdbd",
            text="#ffffff",
            muted="#cfcfcf",
            tile="#ffffff",
        ),
        WrappedTheme(
            key="paper",
            label=_("Paper"),
            bg_top="#fbf7ef",
            bg_bottom="#ead9bd",
            accent="#b3263b",
            accent_2="#00607a",
            text="#1c1a17",
            muted="#4a443b",
            tile="#000000",
        ),
    )
}

DEFAULT_THEME = "neon"

THEME_CHOICES = [(key, theme.label) for key, theme in THEMES.items()]


def get_theme(key):
    return THEMES.get(key) or THEMES[DEFAULT_THEME]


def css_variables(theme):
    """The theme as an inline `style` value for the slides' container -
    a genuinely data-driven style (docs/UI_COMPONENTS.md "Styling
    rules"), since the colors come from the user's choice."""
    return (
        f"--wrapped-bg-top: {theme.bg_top}; --wrapped-bg-bottom: {theme.bg_bottom}; "
        f"--wrapped-accent: {theme.accent}; --wrapped-accent-2: {theme.accent_2}; "
        f"--wrapped-text: {theme.text}; --wrapped-muted: {theme.muted}; "
        f"--wrapped-tile: {theme.tile};"
    )
