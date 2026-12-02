"""Unrelated websites cannot read or mutate the local app through a browser."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest


def secured_app(**options):
    from src.api.request_security import RequestSecurityMiddleware
    app = FastAPI()
    calls = []
    @app.api_route('/api/private', methods=['GET', 'POST'])
    def private():
        calls.append('private')
        return {'private': 'synthetic'}
    @app.get('/oauth2callback')
    def callback():
        return {'callback': True}
    app.add_middleware(RequestSecurityMiddleware, trusted_hosts={'localhost', '127.0.0.1', '::1'}, **options)
    return TestClient(app, base_url='http://localhost:8080'), calls


@pytest.mark.parametrize('method', ['GET', 'POST', 'OPTIONS'])
def test_foreign_origin_is_rejected_before_route(method):
    client, calls = secured_app()
    response = client.request(method, '/api/private', headers={'Origin': 'https://unrelated.example'})
    assert response.status_code == 403
    assert calls == []
    assert 'access-control-allow-origin' not in response.headers


def test_same_origin_and_direct_local_tools_still_work():
    client, calls = secured_app()
    assert client.post('/api/private', headers={'Origin': 'http://localhost:8080'}).status_code == 200
    assert client.get('/api/private').status_code == 200
    assert len(calls) == 2


def test_api_metadata_is_not_cached_by_the_browser():
    client, calls = secured_app()
    response = client.get('/api/private')
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['x-content-type-options'] == 'nosniff'


@pytest.mark.parametrize('headers', [{'Host': 'attacker.example:8080'}, {'Origin': 'null'},
                                    {'Sec-Fetch-Site': 'cross-site'}, {'Sec-Fetch-Site': 'same-site'},
                                    {'Origin': 'http://localhost:9999'}])
def test_rebinding_and_originless_cross_site_requests_are_rejected(headers):
    client, calls = secured_app()
    assert client.get('/api/private', headers=headers).status_code in (400, 403)
    assert calls == []


def test_google_navigation_can_reach_callback_but_not_other_routes():
    client, calls = secured_app()
    headers = {'Sec-Fetch-Site': 'cross-site'}
    assert client.get('/oauth2callback?state=fake', headers=headers).status_code == 200
    assert client.get('/api/private', headers=headers).status_code == 403
    assert calls == []


def test_extra_browser_origin_requires_explicit_configuration():
    client, calls = secured_app(allowed_origins=['http://localhost:9000'])
    assert client.post('/api/private', headers={'Origin': 'http://localhost:9000'}).status_code == 200
    assert client.post('/api/private', headers={'Origin': 'http://localhost:9001'}).status_code == 403
