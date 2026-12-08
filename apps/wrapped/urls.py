from django.urls import path

from . import views

app_name = "wrapped"

urlpatterns = [
    path("", views.WrappedListView.as_view(), name="list"),
    path("<int:year>/", views.WrappedDetailView.as_view(), name="detail"),
    path("<int:year>/theme/", views.WrappedThemeView.as_view(), name="theme"),
    path("<int:year>/share/", views.WrappedShareView.as_view(), name="share"),
    path("<int:year>/image.png", views.WrappedImageView.as_view(), name="image"),
    # Public, token-only links - see views.PublicWrappedView.
    path("s/<str:token>/", views.PublicWrappedView.as_view(), name="public"),
    path("s/<str:token>/image.png", views.PublicWrappedImageView.as_view(), name="public-image"),
]
