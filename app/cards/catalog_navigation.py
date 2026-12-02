"""Published template categories shared by the editor and catalog."""
from urllib.parse import urlencode

from .models import CardTemplate


def category_navigation(url, selected=''):
    categories = list(CardTemplate.objects.filter(status='published').exclude(category='')
                      .order_by('category').values_list('category', flat=True).distinct())
    return [{'label': 'Все', 'url': url, 'active': not selected}] + [
        {'label': category, 'url': url + '?' + urlencode({'category': category}),
         'active': category == selected} for category in categories]
