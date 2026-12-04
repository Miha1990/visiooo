from django.urls import path
from cards import views, asset_views, physical_views
from config import webapp
from config import seo
from cards.studio_views import icon
from cards.visual_views import photo
from cards import icon_views
from cards import chat_views as chat


def root(request):
    return views.public(request, request.domain_binding.root_card.public_id)


from workspaces import booking_views as booking

urlpatterns = [
    path('c/<str:public_id>/booking', booking.public, name='booking_public'),
    path('booking/<str:token>', booking.manage, name='booking_manage'),
    path('booking/<str:token>/calendar.ics', booking.calendar, name='booking_calendar'),
    path('c/<str:public_id>/chat', chat.public_chat, name='card_chat_public'),
    path('c/<str:public_id>/chat/read', chat.public_read, name='card_chat_read'),
    path('chat-images/<uuid:image_id>.webp', chat.image, name='card_chat_image'),
    path('button-icons/<str:name>.svg', icon_views.library, name='button_icon_library'),
    path('c/<str:public_id>/icon-assets/<uuid:asset_id>', icon_views.public_asset, name='button_icon_public'),
    path('template-photos/<uuid:pk>.webp', photo, name='template_photo'),
    path('template-icons/<uuid:pk>.svg', icon, name='template_icon'),
    path('robots.txt', seo.robots),
    path('sitemap.xml', seo.sitemap),
    path('favicon.ico', webapp.favicon),
    path('apple-touch-icon.png', webapp.apple_touch_icon),
    path('apple-touch-icon-precomposed.png', webapp.apple_touch_icon),
    path('', root, name='domain_root'),
    path('c/<str:public_id>', views.public, name='public'),
    path('c/<str:public_id>/contact.vcf', views.vcard, name='vcard'),
    path('c/<str:public_id>/qr.png', views.public_qr, name='public_qr'),
    path('c/<str:public_id>/assets/<uuid:asset_id>', asset_views.public, name='public_asset'),
    path('p/<str:public_id>', physical_views.resolve, name='physical_resolve'),
]
