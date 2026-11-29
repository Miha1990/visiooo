"""Production baseline for the 6-vCPU/12-GB host; tune against measured latency."""
import os


def number(name, default, minimum, maximum):
    value = int(os.environ.get(name, default))
    if not minimum <= value <= maximum:
        raise ValueError(f'{name} must be between {minimum} and {maximum}')
    return value


bind = '0.0.0.0:8000'
worker_class = 'gthread'
workers = number('WEB_WORKERS', 4, 1, 16)
threads = number('WEB_THREADS', 8, 1, 32)
if workers * threads > 64:
    raise ValueError('Keep WEB_WORKERS * WEB_THREADS <= 64 to bound database connections')
if workers > 1 and not os.environ.get('REDIS_URL'):
    raise ValueError('Multiple workers require REDIS_URL for shared rate limits')
worker_connections = 1024
backlog = 2048
timeout = 60
graceful_timeout = 45
keepalive = 5
max_requests = 2000
max_requests_jitter = 250
worker_tmp_dir = '/dev/shm'
accesslog = '-'
errorlog = '-'
capture_output = True
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190
