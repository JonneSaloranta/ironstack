from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.accounts.views import RateLimitedLoginView, RateLimitedPasswordResetView
from apps.social import views_groups as social_views_groups

urlpatterns = [
    path("admin/", admin.site.urls),
    # Must come before django.contrib.auth.urls' own "login/"/
    # "password_reset/" below - Django resolves urlpatterns in order
    # and both mount at "accounts/", so these are what actually serve
    # those two URLs, under the same "login"/"password_reset" names
    # every existing {% url %}/reverse() call already uses (see
    # apps.accounts.views.RateLimitedLoginView/
    # RateLimitedPasswordResetView).
    path("accounts/login/", RateLimitedLoginView.as_view(), name="login"),
    path(
        "accounts/password_reset/",
        RateLimitedPasswordResetView.as_view(),
        name="password_reset",
    ),
    path("accounts/", include("django.contrib.auth.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("exercises/", include("apps.exercises.urls")),
    path("programs/", include("apps.programs.urls")),
    path("workouts/", include("apps.workouts.urls")),
    path("records/", include("apps.records.urls")),
    path("measurements/", include("apps.measurements.urls")),
    path("activities/", include("apps.activities.urls")),
    path("analytics/", include("apps.analytics.urls")),
    path("nutrition/", include("apps.nutrition.urls")),
    path("stretching/", include("apps.stretching.urls")),
    # The instance namespace is the API version (DRF NamespaceVersioning,
    # docs/API.md "Versioning") - a v2 would be another include of an
    # apps.api URLconf under "api/v2/" with namespace="v2".
    path("api/v1/", include("apps.api.urls", namespace="v1")),
    path("api/keys/", include("apps.api.urls_web")),
    path("api/docs/", include("apps.api.urls_docs")),
    path("social/", include("apps.social.urls", namespace="social")),
    path("coaching/", include("apps.coaching.urls", namespace="coaching")),
    path("tutorials/", include("apps.tutorials.urls", namespace="tutorials")),
    path("assistant/", include("apps.assistant.urls", namespace="assistant")),
    path("wrapped/", include("apps.wrapped.urls", namespace="wrapped")),
    # Un-namespaced and outside "social/" deliberately - the shape a
    # group invite link is shared in, /group/invite/<code>/, matters
    # more here than staying consistent with this app's other URLs
    # living under one prefix.
    path(
        "group/invite/<str:code>/",
        social_views_groups.group_invite_join,
        name="group-invite-join",
    ),
    path("", include("apps.core.urls")),
]

if settings.AUTHENTIK_ENABLED:
    # "oidc/authenticate/", "oidc/callback/", "oidc/logout/" (see
    # mozilla_django_oidc.urls) - gated the same way settings.
    # AUTHENTICATION_BACKENDS/OIDC_* config.settings.base is, so a
    # request never reaches a view that would fail with a confusing
    # error against unconfigured OIDC_OP_* endpoints. The callback
    # path is what AUTHENTIK_CLIENT_ID's redirect URI in Authentik
    # must point at: f"{this app's base URL}/oidc/callback/".
    urlpatterns += [path("oidc/", include("mozilla_django_oidc.urls"))]

if settings.DEBUG:
    # Production/dev-in-Docker both serve MEDIA_URL from nginx directly
    # (compose/nginx/nginx.conf's own "/media/" location, reading the
    # same media_data volume django-web writes to) - this is only for
    # `manage.py runserver` outside Docker, which has no such reverse
    # proxy in front of it to serve an uploaded ExerciseImage back out.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
