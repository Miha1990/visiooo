import uuid

from django.core import signing

from .services import PRICES


def plans_for(workspace, card_id=None):
    plans = []
    for period, price in PRICES.items():
        payload = {'workspace': str(workspace.pk), 'period': period, 'id': str(uuid.uuid4())}
        if card_id:
            payload.update(mode='embedded', card_id=str(card_id))
        plans.append({'period': period, 'price': price, 'label': 'Месяц' if period == 'month' else 'Год',
                      'token': signing.dumps(payload, salt='checkout')})
    return plans
