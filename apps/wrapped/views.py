"""Wrapped pages - docs/WRAPPED.md. Thin: every figure comes from
apps.wrapped.services, every pixel of the share image from
apps.wrapped.image."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from . import image as wrapped_image
from . import services
from .themes import THEMES, css_variables, get_theme


def _available_or_404(user, year):
    if not services.is_available(user, year):
        raise Http404
    return services.get_wrapped(user, year)


def _slides_context(row, stats):
    theme = get_theme(row.theme)
    return {
        "wrapped": row,
        "p": services.present(stats, row.user),
        "theme": theme,
        "theme_style": css_variables(theme),
    }


def _png_response(row, stats, kind, *, download, public=False):
    png = wrapped_image.render_png(
        services.present(stats, row.user),
        theme_key=row.theme,
        display_name=row.user.public_display_name(),
        language=row.user.language,
        kind=kind,
    )
    response = HttpResponse(png, content_type="image/png")
    if download:
        response["Content-Disposition"] = (
            f'attachment; filename="ironstack-wrapped-{row.year}.png"'
        )
    # Cheap to redraw, but a public link can be fetched by every unfurler
    # in a group chat at once; a short cache absorbs that without keeping
    # a changed theme stale for long.
    response["Cache-Control"] = f"{'public' if public else 'private'}, max-age=60"
    return response


def _kind(request):
    return "preview" if request.GET.get("kind") == "preview" else "story"


class WrappedListView(LoginRequiredMixin, TemplateView):
    """Profile -> Wrapped: every year the user can open, newest first."""

    template_name = "wrapped/wrapped_list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["years"] = services.available_years(user)
        upcoming = services.upcoming_year(user)
        context["upcoming_year"] = upcoming
        context["upcoming_date"] = services.release_date(upcoming) if upcoming else None
        return context


class WrappedDetailView(LoginRequiredMixin, TemplateView):
    template_name = "wrapped/wrapped_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        row, stats = _available_or_404(self.request.user, kwargs["year"])
        context.update(_slides_context(row, stats))
        context["themes"] = THEMES.values()
        context["is_live"] = row.finalized_at is None
        if row.share_token:
            context["public_url"] = self.request.build_absolute_uri(
                reverse("wrapped:public", args=[row.share_token])
            )
        return context


class WrappedThemeView(LoginRequiredMixin, View):
    def post(self, request, year):
        row, _stats = _available_or_404(request.user, year)
        try:
            services.set_theme(row, request.POST.get("theme", ""))
        except ValueError:
            messages.error(request, _("Choose one of the themes."))
        else:
            messages.success(request, _("Theme saved."))
        return redirect(reverse("wrapped:detail", args=[year]) + "#wrapped-share")


class WrappedShareView(LoginRequiredMixin, View):
    """Turns the public link on or off."""

    def post(self, request, year):
        row, _stats = _available_or_404(request.user, year)
        if request.POST.get("action") == "disable":
            services.disable_sharing(row)
            messages.success(request, _("Public link turned off. The old link no longer works."))
        else:
            services.enable_sharing(row)
            messages.success(request, _("Public link created."))
        return redirect(reverse("wrapped:detail", args=[year]) + "#wrapped-share")


class WrappedImageView(LoginRequiredMixin, View):
    def get(self, request, year):
        row, stats = _available_or_404(request.user, year)
        return _png_response(row, stats, _kind(request), download="download" in request.GET)


def _shared_or_404(token):
    row = services.shared_wrapped(token)
    if row is None:
        raise Http404
    return row, services.get_wrapped(row.user, row.year)[1]


class PublicWrappedView(TemplateView):
    """The public link: anyone with it sees the slides, nothing else of
    the owner's. No login, and no way to find it without the token."""

    template_name = "wrapped/wrapped_public.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        row, stats = _shared_or_404(kwargs["token"])
        context.update(_slides_context(row, stats))
        context["display_name"] = row.user.public_display_name()
        context["image_url"] = self.request.build_absolute_uri(
            reverse("wrapped:public-image", args=[row.share_token]) + "?kind=preview"
        )
        return context


class PublicWrappedImageView(View):
    def get(self, request, token):
        row, stats = _shared_or_404(token)
        return _png_response(
            row, stats, _kind(request), download="download" in request.GET, public=True
        )
