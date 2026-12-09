"""Apply presentation to existing content without importing sample elements."""
from copy import deepcopy


def match_items(current, samples, kind):
    used = set()
    result = {}
    for index, item in enumerate(current):
        matches = [i for i, sample in enumerate(samples) if kind(sample) == kind(item)]
        if not matches:
            continue
        source = next((i for i in matches if i not in used), matches[0])
        used.add(source)
        result[index] = source
    return result


def apply_theme(content, blueprint):
    layout = deepcopy(content.get('layout', {}))
    sample_layout = blueprint.get('layout', {})
    typography = blueprint.get('typography', {})
    old_typography = content.get('typography', {})
    fields = {}
    block_map = {key: key for key in content['design']['blocks']}
    for role, value in [('logo', content.get('logoAssetId') or content['design'].get('images', {}).get('logo')),
                        ('business', content.get('business')), ('booking', content.get('bookingEnabled')),
                        ('daisy', content.get('daisy')), ('primary', content.get('primaryAction'))]:
        if value:
            block_map[role] = role
    if content.get('primaryAction'):
        block_map['primaryAction'] = 'primaryAction'

    def text_style(target, source):
        style = deepcopy(typography.get('fields', {}).get(source, {}))
        # Links belong to the customer's text, not the sample's character ranges.
        style.pop('runs', None)
        links = [{key: run[key] for key in ('start', 'end', 'href')}
                 for run in old_typography.get('fields', {}).get(target, {}).get('runs', []) if run.get('href')]
        if links:
            style['runs'] = links
        if style:
            fields[target] = style

    def geometry(group, target, source):
        previous = layout.get(group, {}).get(str(target), {})
        sample = sample_layout.get(group, {}).get(str(source), {}) if source is not None else {}
        cfg = deepcopy(sample or previous)
        if not sample:
            for key in ('style', 'backgroundColor', 'radius', 'photoStyle'):
                cfg.pop(key, None)
        # Keep the existing arrangement and ownership of grouped contacts.
        for key in ('offsetX', 'offsetY'):
            if key in previous:
                cfg[key] = previous[key]
        if 'cells' in cfg:
            for key in ('column', 'row'):
                cfg['cells'].pop(key, None)
                if key in previous.get('cells', {}):
                    cfg['cells'][key] = previous['cells'][key]
        if cfg:
            layout.setdefault(group, {})[str(target)] = cfg
        elif group in layout:
            layout[group].pop(str(target), None)

    def buttons(current, samples, prefix):
        key = lambda button: 'phone' if button.get('kind') == 'other_phone' else button.get('kind')
        pairs = match_items(current, samples, key)
        for index, item in enumerate(current):
            source = pairs.get(index)
            sample = samples[source] if source is not None else (samples[0] if samples else {})
            for name in ('style', 'appearance'):
                if name in sample:
                    item[name] = deepcopy(sample[name])
                else:
                    item.pop(name, None)
            icon = deepcopy(sample.get('icon', {}))
            if source is None and icon:
                # Share size, colour and placement without turning a phone into a social logo.
                identity = {name: value for name, value in item.get('icon', {}).items()
                            if name in ('source', 'name', 'customAssetId', 'enabled')}
                for name in ('source', 'name', 'customAssetId', 'enabled'):
                    icon.pop(name, None)
                icon.update(identity or {'source': 'auto'})
            if icon:
                item['icon'] = icon
            else:
                item.pop('icon', None)
            text_style(f'{prefix}.{index}', f'{prefix}.{source}' if source is not None else f'{prefix}.0')
            if prefix == 'button':
                geometry('buttons', index, source)

    buttons(content.get('buttons', []), blueprint.get('buttons', []), 'button')
    if content.get('daisy'):
        buttons(content['daisy'].get('items', []), blueprint.get('daisy', {}).get('items', []), 'daisy')

    blocks, samples = content.get('textBlocks', []), blueprint.get('textBlocks', [])
    for index, source in match_items(blocks, samples, lambda block: block.get('type', 'text')).items():
        block, sample = blocks[index], samples[source]
        block_map[block['id']] = sample['id']
        items, sample_items = block.get('items', []), sample.get('items', [])
        item_kind = lambda item: 'image' if item['kind'] == 'photo' else item['kind']
        pairs = match_items(items, sample_items, item_kind)
        for at, item in enumerate(items):
            sample_item = sample_items[pairs[at]] if at in pairs else None
            geometry('elements', item['id'], sample_item['id'] if sample_item else None)
    for block in blocks:
        if block['id'] not in block_map:
            block_map[block['id']] = None
            for item in block.get('items', []):
                geometry('elements', item['id'], None)

    old_settings = content.get('blockSettings', {})
    settings, button_settings = {}, {}
    for target, source in block_map.items():
        geometry('blocks', target, source)
        previous = old_settings.get(target, {})
        sample = blueprint.get('blockSettings', {}).get(source, {})
        cfg = {key: deepcopy(value) for key, value in sample.items() if key in ('opacity', 'style')}
        if 'collapsible' in previous:
            cfg['collapsible'] = previous['collapsible']
        if cfg:
            settings[target] = cfg
        previous_button = content.get('buttonSettings', {}).get(target, {})
        sample_button = blueprint.get('buttonSettings', {}).get(source, {})
        button_cfg = {key: deepcopy(value) for key, value in previous_button.items() if key not in ('style', 'icon')}
        button_cfg.update({key: deepcopy(value) for key, value in sample_button.items() if key in ('style', 'icon')})
        if button_cfg:
            button_settings[target] = button_cfg
        if target.startswith('text-'):
            text_style(target, source)

    for key in set(old_typography.get('fields', {})) | set(typography.get('fields', {})):
        if not key.startswith(('button.', 'daisy.', 'text-')):
            text_style(key, key)
    content['typography'] = {**{key: deepcopy(value) for key, value in typography.items() if key != 'fields'}, 'fields': fields}
    content['blockSettings'], content['buttonSettings'] = settings, button_settings
    for key, value in sample_layout.items():
        if key not in ('blocks', 'buttons', 'elements', 'order', 'buttonOrder', 'avatarCrop', 'coverPosition'):
            layout[key] = deepcopy(value)
    # Keep only configurations belonging to existing elements.
    button_ids = {str(i) for i in range(len(content.get('buttons', [])))}
    element_ids = {item['id'] for block in blocks for item in block.get('items', [])}
    for group, allowed in [('buttons', button_ids), ('blocks', set(block_map)), ('elements', element_ids)]:
        if group in layout:
            layout[group] = {key: value for key, value in layout[group].items() if key in allowed}
    content['layout'] = layout
    return content
