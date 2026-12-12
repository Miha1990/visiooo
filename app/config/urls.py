from django.contrib import admin
from django.urls import path
from django.views.generic import TemplateView
from accounts import views as accounts
from accounts.forms import LoginForm
from accounts import password_reset
from accounts import registration
from cards import views
from cards import asset_views
from cards import physical_views
from cards import examples
from cards import site_analytics
from cards import address_search
from cards import icon_views
from cards import studio_views as studio
from cards import visual_views as visual
from cards import client_content
from cards import chat_views as chat
from cards import ai_views
from cards import ai_knowledge_views
from cards import max_app
from workspaces import push_views as push
from domains import views as domain_views
from billing import views as billing
from . import legal_views
from . import webapp
from . import seo

from workspaces import booking_views as booking

urlpatterns = [
    path('app/ai', ai_views.assistant, name='ai_assistants'),
    path('app/ai/knowledge/export', ai_knowledge_views.export, name='ai_knowledge_export'),
    path('app/ai/knowledge/progress', ai_knowledge_views.progress, name='ai_knowledge_progress'),
    path('app/cards/<uuid:pk>/assistant', ai_views.legacy, name='ai_assistant'),
    path('max/app', max_app.entry, name='max_app_entry'),
    path('max/share/<uuid:pk>', max_app.share_preview, name='max_share_preview'),
    path('max/cards/<uuid:pk>', max_app.card, name='max_app_card'),
    path('max/cards/<uuid:pk>/preview.png', max_app.preview, name='max_app_preview'),
    path('max/cards/<uuid:pk>/share', max_app.prepare_share, name='max_app_share'),
    path('app/bookings', booking.index, name='bookings'),
    path('app/cards/<uuid:pk>/booking-preview', booking.preview, name='booking_preview'),
    path('c/<str:public_id>/booking', booking.public, name='booking_public'),
    path('booking/<str:token>', booking.manage, name='booking_manage'),
    path('booking/<str:token>/calendar.ics', booking.calendar, name='booking_calendar'),
    path('app/push',push.settings_page,name='push_settings'),
    path('app/push/config',push.config,name='push_config'),
    path('app/push/preferences',push.preferences,name='push_preferences'),
    path('app/push/subscription',push.subscription,name='push_subscription'),
    path('app/push-worker.js',push.worker,name='push_worker'),
    path('app/chat', chat.settings_page, name='card_chat_settings'),
    path('app/chat/save', chat.settings_save, name='card_chat_save'),
    path('app/chat/preview', chat.preview, name='card_chat_preview'),
    path('app/chat/images', chat.upload_image, name='card_chat_image_upload'),
    path('app/chats', chat.inbox, name='card_chat_inbox'),
    path('app/chats/data', chat.conversations, name='card_chat_list'),
    path('app/chats/<uuid:thread_id>', chat.conversation, name='card_chat_thread'),
    path('app/cards/<uuid:pk>/chat', chat.legacy, {'destination':'card_chat_settings'}),
    path('app/cards/<uuid:pk>/chat/save', chat.legacy, {'destination':'card_chat_save'}),
    path('app/cards/<uuid:pk>/chat/preview', chat.legacy, {'destination':'card_chat_preview'}),
    path('app/cards/<uuid:pk>/chat/images', chat.legacy, {'destination':'card_chat_image_upload'}),
    path('app/cards/<uuid:pk>/chats', chat.legacy, {'destination':'card_chat_inbox'}),
    path('app/cards/<uuid:pk>/chats/data', chat.legacy, {'destination':'card_chat_list'}),
    path('app/cards/<uuid:pk>/chats/<uuid:thread_id>', chat.legacy, {'destination':'card_chat_thread'}),
    path('c/<str:public_id>/chat', chat.public_chat, name='card_chat_public'),
    path('c/<str:public_id>/chat/read', chat.public_read, name='card_chat_read'),
    path('chat-images/<uuid:image_id>.webp', chat.image, name='card_chat_image'),
    path('app/icons/config', icon_views.config, name='icon_config'),
    path('app/icons/search', icon_views.search, name='icon_search'),
    path('app/icons/resolve', icon_views.resolve, name='icon_resolve'),
    path('app/cards/<uuid:pk>/icons/upload', icon_views.upload, name='button_icon_upload'),
    path('app/icon-assets/<uuid:asset_id>', icon_views.preview_asset, name='button_icon_preview'),
    path('c/<str:public_id>/icon-assets/<uuid:asset_id>', icon_views.public_asset, name='button_icon_public'),
    path('button-icons/<str:name>.svg', icon_views.library, name='button_icon_library'),
    path('app/address-search', address_search.search, name='address_search'),
    path('app/cards/<uuid:pk>/content-media', client_content.media, name='card_content_media'),
    path('app/cards/<uuid:pk>/design', visual.edit, name='visual_card'),
    path('app/cards/<uuid:pk>/design/media', visual.media, name='visual_card_media'),
    path('control/template-media', visual.media, name='visual_media'),
    path('template-photos/<uuid:pk>.webp', visual.photo, name='template_photo'),
    path('control/templates', studio.index, name='template_studio'),
    path('control/templates/new', studio.create, name='template_create'),
    path('control/templates/<uuid:pk>/flexible', studio.flexible, name='template_flexible'),
    path('control/template-cards/<uuid:pk>/publish', studio.send, name='template_send'),
    path('control/templates/<uuid:pk>', studio.edit, name='template_edit'),
    path('control/templates/<uuid:pk>/archive', studio.archive, name='template_archive'),
    path('control/templates/from-card/<uuid:pk>', studio.from_card, name='template_from_card'),
    path('control/icons', studio.icons, name='template_icons'),
    path('template-icons/<uuid:pk>.svg', studio.icon, name='template_icon'),
    path('app/cards/<uuid:pk>/templates', studio.catalog, name='template_catalog'),
    path('app/templates', studio.catalog, name='template_catalog_create'),
    path('templates', studio.public_catalog, name='public_templates'),
    path('templates/<uuid:pk>', studio.template_detail, name='template_detail'),
    path('templates/<uuid:pk>/preview', studio.template_preview, name='template_preview'),
    path('app/templates/<uuid:pk>/assets/<uuid:asset_id>', studio.asset, name='template_asset'),
    path('app/templates/<uuid:pk>/icons/<uuid:asset_id>', studio.asset, {'icon': True}, name='template_button_icon'),
    path('robots.txt', seo.robots, name='robots'),
    path('sitemap.xml', seo.sitemap, name='sitemap'),
    path('favicon.ico', webapp.favicon, name='favicon'),
    path('apple-touch-icon.png', webapp.apple_touch_icon, name='apple_touch_icon'),
    path('apple-touch-icon-precomposed.png', webapp.apple_touch_icon),
    path('manifest.webmanifest', webapp.manifest, name='webapp_manifest'),
    path('', views.home, name='home'),
    path('pricing', TemplateView.as_view(template_name='pricing.html'), name='pricing'),
    path('contacts', TemplateView.as_view(template_name='contacts.html'), name='contacts'),
    path('legal/<slug:slug>', legal_views.document, name='legal_document'),
    path('examples/<slug:slug>', examples.detail, name='example'),
    path('examples/<slug:slug>/qr.png', examples.qr, name='example_qr'),
    path('examples/<slug:slug>/contact.vcf', examples.vcard, name='example_vcard'),
    path('admin/analytics/', admin.site.admin_view(site_analytics.dashboard), name='admin_site_analytics'),
    path('admin/', admin.site.urls),
    path('accounts/register', registration.start, name='register'),
    path('accounts/registration-code', registration.confirm, name='registration_code'),
    path('accounts/registration-code/resend', registration.resend, name='registration_code_resend'),
    path('accounts/login', accounts.SessionLoginView.as_view(template_name='accounts/login.html', authentication_form=LoginForm), name='login'),
    path('accounts/logout', accounts.SessionLogoutView.as_view(), name='logout'),
    path('accounts/verify/<str:token>', accounts.verify, name='verify'),
    path('accounts/resend', accounts.resend, name='resend'),
    path('accounts/password-reset', password_reset.request_reset, name='password_reset'),
    path('accounts/password-reset/sent', TemplateView.as_view(template_name='accounts/password_reset_sent.html'), name='password_reset_sent'),
    path('accounts/password-reset/<str:token>', password_reset.confirm_reset, name='password_reset_confirm'),
    path('app/cards', views.dashboard, name='dashboard'),
    path('app/menu', views.client_menu, name='client_menu'),
    path('app/analytics', views.client_analytics, name='client_analytics'),
    path('app/subscription', billing.index, name='subscription'),
    path('app/subscription/checkout', billing.checkout, name='checkout'),
    path('app/subscription/promo', billing.redeem_promo, name='redeem_promo'),
    path('app/payments/<uuid:pk>', billing.detail, name='payment_detail'),
    path('app/payments/<uuid:pk>/check', billing.check, name='payment_check'),
    path('app/payments/<uuid:pk>/status', billing.status, name='payment_status'),
    path('payments/yookassa/notification', billing.notification, name='payment_notification'),
    path('app/domains', domain_views.index, name='domains'),
    path('app/domains/<uuid:pk>/qr.png', domain_views.qr, name='domain_qr'),
    path('app/domains/<uuid:pk>/target', domain_views.target, name='domain_target'),
    path('app/domains/<uuid:pk>/<str:operation>', domain_views.action, name='domain_action'),
    path('app/physical-cards', physical_views.index, name='physical_index'),
    path('control/physical-cards', physical_views.issue, name='physical_issue'),
    path('control/physical-cards/export.csv', physical_views.stock_csv, name='physical_stock_csv'),
    path('control/physical-cards/<uuid:pk>/qr.png', physical_views.stock_qr, name='physical_stock_qr'),
    path('activate/<str:public_id>', physical_views.activate, name='physical_activate'),
    path('app/physical-cards/<uuid:pk>', physical_views.edit, name='physical_edit'),
    path('app/physical-cards/<uuid:pk>/qr.png', physical_views.qr, name='physical_qr'),
    path('p/<str:public_id>', physical_views.resolve, name='physical_resolve'),
    path('app/cards/<uuid:pk>/edit', views.edit, name='edit'),
    path('app/cards/<uuid:pk>/address', views.address_available, name='card_address_available'),
    path('app/cards/<uuid:pk>/publish', views.publish, name='publish'),
    path('app/cards/<uuid:pk>/unpublish', views.unpublish, name='unpublish'),
    path('app/cards/<uuid:pk>/delete', views.delete, name='delete'),
    path('app/cards/<uuid:pk>/qr.png', views.qr, name='qr'),
    path('app/assets', asset_views.upload, name='upload_asset'),
    path('app/cards/<uuid:pk>/avatar/crop-preview', asset_views.avatar_crop_preview, name='avatar_crop_preview'),
    path('app/cards/<uuid:pk>/avatar/remove', asset_views.remove, name='remove_avatar'),
    path('app/cards/<uuid:pk>/assets/<uuid:asset_id>', asset_views.preview, name='preview_asset'),
    path('c/<str:public_id>', views.public, name='public'),
    path('c/<str:public_id>/contact.vcf', views.vcard, name='vcard'),
    path('c/<str:public_id>/qr.png', views.public_qr, name='public_qr'),
    path('c/<str:public_id>/assets/<uuid:asset_id>', asset_views.public, name='public_asset'),
    path('health/live', views.live), path('health/ready', views.ready),
]
