"""Restrict browser origins and Host headers; this is not OS-user authentication."""
import os
from urllib.parse import urlsplit

from starlette.responses import JSONResponse


def origin_key(value):
    try:
        url = urlsplit(value)
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password
                or url.path not in ('', '/') or url.query or url.fragment):
            return None
        return url.scheme.lower(), url.hostname.lower(), url.port or (443 if url.scheme == 'https' else 80)
    except (ValueError, TypeError):
        return None


def security_configuration(environ=None):
    environment = os.environ if environ is None else environ
    hosts = {'localhost', '127.0.0.1', '::1'}
    hosts.update(part.strip().lower() for part in environment.get('WHISPER_TRUSTED_HOSTS', '').split(',') if part.strip())
    render = environment.get('RENDER_EXTERNAL_URL', '')
    if origin_key(render):
        hosts.add(urlsplit(render).hostname.lower())
    if '*' in hosts:
        raise ValueError('WHISPER_TRUSTED_HOSTS requiere nombres explícitos, sin comodines.')
    if environment.get('TESTING') == '1':
        hosts.add('testserver')
    origins = [part.strip().rstrip('/') for part in environment.get('WHISPER_ALLOWED_ORIGINS', '').split(',') if part.strip()]
    if any(origin_key(value) is None for value in origins):
        raise ValueError('WHISPER_ALLOWED_ORIGINS requiere orígenes HTTP/HTTPS explícitos.')
    return hosts, origins


class RequestSecurityMiddleware:
    def __init__(self, app, trusted_hosts, allowed_origins=()):
        self.app = app
        self.hosts = set(trusted_hosts)
        self.origins = {origin_key(value) for value in allowed_origins}

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        # Reject duplicate security headers instead of interpreting ambiguous values.
        pairs = scope.get('headers', [])
        headers = {key.lower(): value.decode('latin1') for key, value in pairs}
        duplicates = any(sum(key.lower() == target for key, _ in pairs) > 1
                         for target in (b'host', b'origin', b'sec-fetch-site'))
        scheme = scope.get('scheme', 'http')
        authority = headers.get(b'host', '')
        own_origin = origin_key(f'{scheme}://{authority}')
        if duplicates or own_origin is None or own_origin[1] not in self.hosts:
            return await JSONResponse({'detail': 'Host no permitido.'}, status_code=400)(scope, receive, send)
        # OAuth navigation from Google is allowed only on callback GET routes;
        # the callback must validate its one-use state before exchanging codes.
        callback = scope['method'] == 'GET' and scope['path'] in ('/oauth2callback', '/api/auth/drive/callback')
        origin = headers.get(b'origin')
        foreign = ((origin is not None and origin_key(origin) not in ({own_origin} | self.origins))
                   or (origin is None and headers.get(b'sec-fetch-site') in ('cross-site', 'same-site')))
        if foreign and not callback:
            return await JSONResponse({'detail': 'Origen no permitido.'}, status_code=403)(scope, receive, send)
        async def secure_send(message):
            if message['type'] == 'http.response.start':
                protected = {b'x-content-type-options': b'nosniff', b'referrer-policy': b'no-referrer'}
                if scope['path'].startswith('/api/'):
                    protected[b'cache-control'] = b'no-store'
                existing = [(key, value) for key, value in message.get('headers', []) if key.lower() not in protected]
                message = {**message, 'headers': existing + list(protected.items())}
            await send(message)
        await self.app(scope, receive, secure_send)
