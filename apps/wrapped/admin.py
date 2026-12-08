from django.contrib import admin

from .models import WrappedYear


@admin.register(WrappedYear)
class WrappedYearAdmin(admin.ModelAdmin):
    list_display = ("user", "year", "theme", "finalized_at", "is_shared")
    list_filter = ("year", "theme")
    search_fields = ("user__username",)
    readonly_fields = ("stats", "finalized_at", "share_token", "created_at", "updated_at")

    @admin.display(boolean=True)
    def is_shared(self, obj):
        return bool(obj.share_token)
