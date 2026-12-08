# UI component reference

The rulebook for building or changing any template, so every page looks and
behaves the same. `docs/UI.md` explains *why* things are the way they are
(history, regressions, product reasoning); this file says *what to use*.
Read this before touching `templates/` or `static/css/base.css`.

When a page needs something this file doesn't cover, extend an existing
pattern (and add it here) rather than inventing a one-off. If a page
deliberately breaks a rule, list it under "Accepted exceptions" below.

## Page skeleton

Every signed-in page extends `base.html` and follows this order:

```django
{% extends "base.html" %}
{% load i18n %}
{% block title %}{% trans "Page name" %} - IronStack{% endblock %}
{% block content %}
{% include "core/_breadcrumbs.html" with ... %}   {# only on pages two+ levels deep #}
<div class="top-bar">
  <h1 class="no-margin">{% trans "Page name" %}</h1>
</div>
<div class="top-bar-actions">…</div>              {# optional; a sibling right after .top-bar, never inside it #}

… sections / cards …

<p><a class="button-link" href="…">&larr; {% trans "Back to X" %}</a></p>
{% endblock %}
```

- `<title>` is always `<Page name> - IronStack`.
- The `<h1>` lives in `.top-bar`, and that's the only `<h1>` on the page.
- `.top-bar` holds only the title. `.top-bar-actions`, directly after it,
  holds status tags (`.tag`) and the page's own entry points:
  - list pages: **"New"** as primary `a.button` (plain "New" - the page title
    already says what), then secondary extras like "Import";
  - detail pages: **"Edit"** as `.button-secondary` (editing isn't what a
    detail page is for), plus other secondary actions (Export, …).
- The bottom "Back to X" link is the last thing on the page. Exceptions:
  chat threads (`message_thread`, `group_thread`, the assistant's
  `conversation_detail`), which put the back link in the top bar because the message composer sits at the bottom.
- Signed-out pages (login, signup, 2FA verify) use
  `registration/_auth_brand.html` instead of a `.top-bar`.

## Headings

There are exactly two `<h2>` styles:

| Use | Markup | Looks like |
|---|---|---|
| Section label **between** cards | `<h2>Section</h2>` | small, muted, uppercase "eyebrow" |
| Title **inside** a card | `<h2 class="card-title">Title</h2>` | normal text color, 1.15rem |

- Don't put a bare eyebrow `<h2>` inside a `.card`.
- `<h3>` only below an `<h2>` in the same container (modals, the API help).
- Modal titles: `<h2 class="no-margin">` inside `.modal-header`.
- Every card that has a title uses `h2.card-title` - also result cards,
  meal cards and settings cards. Extra context after the title goes in a
  `<span class="text-muted">` inside the `<h2>` or a following `<p>`.
- `<strong>` is for a **list row's item name** (a recipe, a key, a member)
  and for the headline inside an `a.card.card-link` nudge - never a card's
  section title.

## Cards and rows

| Pattern | Class | When |
|---|---|---|
| Plain content box | `.card` | the default container for anything |
| Whole card is one link | `a.card.card-link` | a nudge/shortcut with one destination (dashboard's "Continue workout", body-tracking reminder) |
| Text + actions on one row | `.card-action-row` | a list row or card with its own button(s): text first, actions last |
| Settings-list row | `.settings-row` (+ `core/_chevron.html`) | profile-style navigation lists |
| Item name linking to its detail page | `.inline-item-link` | a food/recipe/exercise name inside a row |
| Key figures | `<dl class="stat-row">` + `.stat-figure` on numbers | 2–4 numbers side by side |
| Big single number | `.stat-value` / `.stat-value-lg` | one headline figure |
| Admin/destructive section | `.danger-zone` | staff-only or account-level dangerous actions |
| Sub-group label in a long form | `.field-group-label` | profile preferences |
| Collapsible section | `<details class="card preferences">` + `<summary><h2 class="card-title no-margin">` (add `open` when its form has errors) | diary quick entry, shopping days; profile preferences uses a `.settings-row` summary (title, description, chevron turned down) to match its neighbouring rows |

**Rows must not depend on their text's length.** In a `.card-action-row`
the first child (hidden inputs skipped) is the text column: it takes the
remaining width and wraps inside itself, long compound words included. The
actions never shrink and never move under the text; a group of several
(`<div class="row">`, e.g. a quantity box + Add, Edit + Delete) is stacked
on a phone and side by side from 768px - the same on every row. Don't use a
`.card-action-row` for two pieces of text (a title and its totals): use an
`h2.card-title` and a `<p>`. A list shown as a table uses `.list-table` with
`.cell-text` (wraps, takes the room), `.cell-number`/`.cell-fit` (narrow,
no wrap). Long words wrap everywhere in cards and headings; never inside a
button. `apps/core/test_layout.py` (browser suite, `-m accessibility`)
renders the variable-content pages at 360px with long Finnish content and
fails on overflow or misaligned row actions - add a page there when you add
one whose content varies.

Numbers that should line up (weights, reps, macros, dates in tables) get
`.stat-figure` (monospace, tabular numerals).

## Buttons

Hierarchy (base.css "Buttons: states + one clear hierarchy"):

| Class | Meaning | Examples |
|---|---|---|
| bare `<button>` / `a.button` | **primary** - the one action the screen exists for | Save, Log set, Start workout |
| `.button-secondary` | any other action | Edit (in a row), Import, Export, Full view, ←/→ icon arrows |
| `.button-danger` | destroys or ends something | Delete, Remove, Deactivate, Abandon, Revoke, Leave group |
| `.button-link` | navigation away, not an action | ← Back to X, Cancel |

- At most one primary button per form/screen section.
- No `+` prefix in labels; use text ("New", "Add …").
- Disabled: the `disabled` attribute (or `aria-disabled="true"` on an `<a>`);
  never fake it with color.
- Hover/active states come from `filter` - never hand-pick per-theme colors.
- Icon-only buttons need an `aria-label`. Icons come from
  `core/_icon.html` (add an `elif` for a new one); close buttons use
  `&times;` with `aria-label="Close"` (`.modal-close` / `.pr-toast-close`).
- Row-level buttons sit in `.set-actions` (compact on mouse, 44px on touch).

### Wording (see `docs/UI.md` "Wording glossary")

- **New X** creates a top-level thing; **Add X** puts something into a container.
- **Delete** destroys a user's record; **Remove** detaches from a container;
  **Deactivate** retires a library item that history still points at.
- **Log X** records a measurement/activity/set/food.
- **Save** submits an edit/create form.
- Back links say **"← Back to <place>"**; cancel links say **"← Cancel"**.
  Every create/edit form page ends with one (edit → the object, create → the list).
- The page a nav tab opens uses the tab's name.

## Destructive actions

- Every destructive POST form carries a confirmation:
  `data-confirm="{% filter force_escape %}{% trans "Delete this X?" %}{% endfilter %}"`
  (or `hx-confirm`). `static/js/confirm-dialog.js` renders it. Never call
  `confirm()` in Alpine/inline JS.
- A separate confirm *page* (`*_confirm_delete.html`, `account_delete.html`,
  `backup_restore_confirm.html`) replaces `data-confirm` for the most severe
  actions; its submit is `.button-danger` and it has a Cancel `.button-link`.
- Deletion of a whole object lives on its detail page, not on list rows.

## Forms

```django
<form class="card" method="post">
  {% csrf_token %}
  {% include "core/_form_errors.html" with form=form %}
  {% for field in form %}{% include "core/_field.html" with field=field %}{% endfor %}
  <button type="submit">{% trans "Save" %}</button>
</form>
<p><a class="button-link" href="…">&larr; {% trans "Back to X" %}</a></p>
```

- Always `core/_field.html` (label, help, linked errors, checkbox layout) and
  `core/_form_errors.html` at the top. Never `form.as_p` etc.
- Hand-rolled inputs outside that loop need a `<label>` or `aria-label`.
- Picking several people/things from a known list (clients to share with):
  `apps.core.widgets.SearchablePickerWidget` - search box with suggestions,
  picked items as a removable list; its checkboxes stay the real input and the
  no-JS fallback. For clients use `apps.coaching.forms.ClientPickerField`.
- A list of checkboxes gets its label above it (`_field.html`); only a single
  checkbox sits beside its label.
- An on/off **setting** is a switch: `<label class="checkbox-field">` (the
  set-log flags too, in both set forms). One option among several (meal
  slots, API permissions) and radios stay native controls; base.css sizes
  them to 1.25rem in the theme accent - don't restyle them per page.
- A checkbox inside a table cell (the API key permission grid) has no
  `<label>`, so give it `aria-label="<column> - <row>"`.
- Compact inline forms (set logging, training mode, diary quantity) use
  `.set-field`/`.set-log-form`/`.qty-input` - the only allowed exception to
  `_field.html`.
- Live search: `hx-get` + `hx-trigger="input changed delay:…"` with
  `hx-indicator` pointing at `core/_search_indicator.html`.

## Lists, tables, pagination

- Tables: `<div class="table-wrap"><table class="set-table">…</table></div>`.
  Bar-chart data tables use `.bar-chart-table`. A target across a bar chart is
  `build_bar_series(reference_value=...)`, with a text under the chart saying
  what the line means.
- Pagination: always `{% include "core/_pagination.html" %}` (keeps filters
  via `url_replace`). Optional `page=` / `param=` for a second pager on the
  same page, `anchor=` to land back on the pager after a full page load,
  `label=` for its aria-label. Previous and Next are both
  `.button-secondary`, like every other pair of prev/next arrows (calendar
  months, diary days, training-mode exercises) - the two sides of one
  control always look the same.
- Status/metadata pills: `.tag` (accent), `.tag-success`, `.tag-muted`,
  `.tag-outline`; never rely on color alone - the tag has text.
- Every `<th>` has text; a column that needs none visually (row actions,
  the label column) gets `<span class="visually-hidden">Actions</span>`.
- A comma-separated run of item links in a sentence goes in a
  `.inline-link-list` so each is a 24px target.
- Filters: `.filter-row`; date ranges: `.range-filter` (segmented control).

## States

| State | Use |
|---|---|
| Empty | `{% include "core/_empty_state.html" with message=_("…") hint=_("…") cta_url=… cta_label=_("…") %}` (build the URL first with `{% url … as empty_cta_url %}`) |
| Loading | automatic: the top loading bar (`static/js/page-loading.js`) on every link, form submit and user-started HTMX request, plus `.htmx-request` dimming; `.spinner` / `core/_search_indicator.html` inside the page for slow ones. A link that downloads a file (export, backup) needs the `download` attribute, or the bar waits for a page that never comes |
| Field error | `_field.html` (`.field-error`) |
| Form error | `_form_errors.html` (`.alert.alert-error`) |
| In-page notice | `.alert` + `.alert-info/-warning/-success/-error` |
| Success / feedback | `messages.success(...)` in the view → toast (`.pr-banner`), auto-dismisses after 6 s, paused while hovered or focused; errors never auto-dismiss |
| HTMX failure | handled globally by `static/js/htmx-errors.js` - an error toast with a close button that stays until dismissed |
| Composer that clears after sending (chat, assistant) | `data-reset-on-success` on the form instead of `hx-on::after-request="this.reset()"` - cleared only when the send succeeded and the response has no `X-Form-Rejected` header; put the error in a `[data-form-error]` element inside the form (`HX-Retarget`) so a polled area doesn't wipe it |
| Focus after a swap | automatic (`static/js/htmx-focus.js`) when the swap removed the focused element: mark the field focus should land on with `data-autofocus` (e.g. the set form's weight); otherwise it goes to the same id, the first heading, or the container |
| Long-running admin task | run it in the background and show a polling `.alert` status card (`core/_backup_task_status.html`), never inside the request |

## Modals

`.modal-backdrop` > `.modal-card` (`.modal-card-wide` for long content) >
`.modal-header` (`<h2 class="no-margin">` + `.modal-close`) + `.modal-body`.
Alpine `x-show`; focus trap/return comes free from `static/js/modal-a11y.js`.
Help/info modals open from a round `.help-button`. A modal showing another
page's content loads its body on first open (`hx-trigger="click once"`,
`hx-target="next .modal-body"`) from a fragment view, so the host page stays
light - see `exercises/_exercise_guide_modal.html`.

## Wrapped slides

`templates/wrapped/_slides.html` (docs/WRAPPED.md): a `.wrapped-stage` holding
`section.wrapped-slide[data-slide]` slides, driven by
`static/js/wrapped-slides.js` (`ironstackWrappedSlides`). Inside a slide:
`.wrapped-eyebrow` (small label), `.wrapped-huge` (the headline number),
`.wrapped-lead`, `.wrapped-figures` (a `<dl>` of tiles), `.wrapped-list`
(numbered ranking) and `.wrapped-note`. The stage only uses the Wrapped's own
`--wrapped-*` colors (set inline from `apps.wrapped.themes`), never the app's
`--color-*` palette. Slides never advance by themselves. The stage has no
fixed height: all slides share one grid cell (the hidden ones only
`visibility: hidden`), so it is as tall as its tallest slide - nothing is
cut off, and the height doesn't jump between slides. Its `min-height` keeps it
story-shaped where the window has room; a low window gets tighter type
(`@media (max-height: 50rem)`). The theme picker is
a `fieldset.wrapped-theme-picker` of radio `label.wrapped-theme-option`s with
a `.wrapped-swatch`.

## Guided tours

Every page's tour is in `apps/tutorials/tours.py` (docs/TUTORIALS.md). Its
steps point at `data-tour="<anchor>"` attributes: keep them on the element
that plays that role when you restyle a template, put one on anything new a
tour should explain, and pass `tour_anchor=` to the chart partials. Never
select tour targets by CSS class.

## Styling rules

- No `style=""` attributes, except a value that is genuinely data-driven
  (progress bar width).
- De-emphasise with `--color-text-muted` or a dashed border, never
  `opacity` on text: it silently drops contrast below AA (the month
  calendar's padding days are the one accepted exception).
- Colors only through `--color-*`; spacing `--space-1…6`; type `--text-xs…xl`;
  radii `--radius-sm/--radius/--radius-lg`; shadows `--shadow-*`; stacking
  `--z-*`. Reach for an existing utility (`.row`, `.stack`, `.mt-*`,
  `.text-muted`, `.text-danger`, `.flex-full`, …) before writing new CSS.
- Touch targets ≥ `--touch-target` (2.75rem).
- The page runs edge to edge (`viewport-fit=cover`), and an installed PWA on
  iOS 26+ puts it under a blurred status bar. `body` pads itself by
  `env(safe-area-inset-top)`, so anything fixed or sticky to the top uses
  `top: env(safe-area-inset-top)` (plus its own offset), never a bare `top: 0`.
- Animations respect `prefers-reduced-motion` - a global rule at the end of
  base.css cuts every transition/animation (Alpine's `x-transition` too), so a
  new animation is covered without its own rule.
- The current item in any nav or subnav is `aria-current="page"`.
- A single-letter tag (W, F) is `aria-hidden` with its meaning in a
  `.visually-hidden` span next to it.
- Jargon abbreviations get `<abbr tabindex="0" title="…">` (PR, 1RM, RPE, BMI).
- All user-facing text goes through `{% trans %}`/`{% blocktrans %}`; multi-line
  template comments use `{% comment %}`.

## Accepted exceptions

Places that knowingly differ from the rules above:

- Chat threads put the back link in the top bar (composer is at the bottom) -
  the AI assistant's conversation page too.
- Training mode (`_train_panel.html`) and the set-log form render fields
  compactly without `_field.html`.
- `500.html` is standalone (no context processors), so it can't use the shared
  partials or `{% url %}`.
- Signed-out pages have no `.top-bar`. The public Wrapped page
  (`wrapped_public.html`) is one of them: a centered `<h1>` above the slides.
- Wrapped's `.wrapped-stage` and the theme swatches carry an inline `style`
  with the chosen theme's colors - data-driven (the user's theme choice from
  `apps.wrapped.themes`), and the slides deliberately don't follow the app's
  own theme, since they mirror the share image.
- The Progress page's body measurements card is a `.stat-row` with one figure
  per measurement type logged in the range, so it can exceed 2-4 figures; the
  items wrap cleanly.
- Empty states whose message contains markup (`<abbr>PRs</abbr>`), contains a
  form (dashboard's "Start freeform workout"), or is an `<li>` inside a list
  (`routine_detail.html`) stay hand-written `<div class="card empty-state">`.
- `.empty-state` is also used as a neutral centered notice where nothing is
  "empty": 403/404, invalid group invite, calculator "can't compute" results,
  nutrition target suggestions, training mode's "all done".

## Audit log

### 2026-10-28 - second audit, rendered in a browser

Every page crawled at 320/390/768/1280/1680px in dark and light with
axe-core (`apps/core/test_ui_audit_crawl.py`, opt-in with `UI_AUDIT=1`).
Findings, fixes and what's still open: `docs/ui-ux/audit.md`; token
reference `docs/ui-ux/design-system.md`. Rules added above: native
checkbox/radio vs switch, named grid checkboxes, no empty `<th>`,
`.inline-link-list`, no opacity on text. Also: the workout page's and a
program card's "Add exercise" became secondary (the section's primary is
Complete/Start workout), the group page's back link is last again, the
FABs sit in an `<aside aria-label="Shortcuts">`.

### 2026-10-01 - first full template audit

Found consistent: no stray inline styles, every back link uses
`.button-link` with `&larr;`, no `confirm()` calls, no `form.as_p`, every
table wrapped, no `+`-prefixed labels.

Fixed after the owner's decisions:

1. Card section titles: ~25 `<strong>` titles and 3 in-card eyebrow `<h2>`s
   → `h2.card-title`.
2. Top-bar buttons: "New" → primary, plain "New" everywhere (nutrition,
   groups); "Edit" → secondary everywhere (program, exercise). Program
   list's actions moved into `.top-bar-actions`.
3. 32 hand-written empty states → `core/_empty_state.html`.
4. Stretch-in-routine "Remove" got a confirmation; exercise image "Remove"
   → `.button-danger`; stretch/routine retirement relabelled "Deactivate";
   social back links → "Back to …"; every Cancel has `&larr;`; the month
   calendar's and the pager's "previous" arrows → `.button-secondary` to
   match their "next" arrows (owner-reported); exercise and
   program forms got back links; recipe and food list pagers → the shared
   partial (also fixes their un-encoded search terms).
