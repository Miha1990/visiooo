from django.contrib import admin
from .models import Workspace


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ('owner', 'name', 'chat_enabled', 'chat_access_until')
    list_filter = ('chat_enabled',)
    search_fields = ('owner__email', 'name')
    fields = ('owner', 'name', 'chat_enabled', 'chat_access_until')
    readonly_fields = ('owner',)
    list_select_related = ('owner',)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.chat_enabled:
            from cards.ai_models import AccountAssistant
            AccountAssistant.objects.get_or_create(workspace=obj)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
