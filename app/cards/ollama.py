"""Compatibility entry point; all transport and concurrency lives in AIProvider."""
from .ai_provider import AIUnavailable, get_provider

OllamaUnavailable = AIUnavailable


def generate_reply(prompt, message, history=()):
    from .ai_assistant import build_messages
    from .ai_models import assistant_defaults
    config = assistant_defaults()
    config['business'] = prompt
    return get_provider().generate_response(build_messages(config, message, [], history))
