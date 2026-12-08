from django.core.exceptions import ValidationError


def validate_avatar_crop(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {'x', 'y', 'zoom'}:
        raise ValidationError('Проверьте выбранный ракурс фотографии.')
    for key, low, high in [('x', 0, 100), ('y', 0, 100), ('zoom', 1, 5)]:
        number = value[key]
        if type(number) not in (int, float) or not low <= number <= high:
            raise ValidationError('Проверьте выбранный ракурс фотографии.')
    return dict(value)
