from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import User, LegalAcceptance, AnalyticsConsent
from config.admin_localization import RussianPermissionLabelsMixin
from workspaces.models import Workspace


class AccountOptionsInline(admin.StackedInline):
    model = Workspace
    fk_name = 'owner'
    verbose_name = 'Дополнительные опции аккаунта'
    verbose_name_plural = 'Дополнительные опции аккаунта'
    fields = ('name', 'chat_enabled', 'chat_access_until')
    readonly_fields = ('name',)
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class AccountCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('email',)


class AccountChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = '__all__'


@admin.register(User)
class AccountAdmin(RussianPermissionLabelsMixin, UserAdmin):
    inlines = (AccountOptionsInline,)
    add_form = AccountCreationForm
    form = AccountChangeForm
    ordering = ('email',)
    list_display = ('email', 'email_verified_at', 'is_staff', 'is_active')
    search_fields = ('email',)
    fieldsets = ((None, {'fields': ('email', 'password')}),
                 ('Доступ', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
                 ('Даты', {'fields': ('email_verified_at', 'last_login', 'date_joined')}))
    add_fieldsets = ((None, {'fields': ('email', 'password1', 'password2')}),)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        workspace = Workspace.objects.filter(owner=form.instance, chat_enabled=True).first()
        if workspace:
            from cards.ai_models import AccountAssistant
            AccountAssistant.objects.get_or_create(workspace=workspace)


@admin.register(LegalAcceptance)
class LegalAcceptanceAdmin(admin.ModelAdmin):
    list_display = ('user', 'document', 'version', 'accepted_at')
    list_filter = ('document', 'version')
    search_fields = ('user__email',)
    readonly_fields = tuple(field.name for field in LegalAcceptance._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AnalyticsConsent)
class AnalyticsConsentAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'choice', 'counter_id', 'version')
    list_filter = ('choice', 'version')
    readonly_fields = tuple(field.name for field in AnalyticsConsent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
