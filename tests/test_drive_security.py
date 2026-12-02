"""Google authorizations stay server-side and OAuth responses must match a live flow."""
import asyncio
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from src.api import server
from src.api.routers import drive
from src.storage import drive_client


def test_status_does_not_disclose_tokens(tmp_path, monkeypatch):
    token = tmp_path / 'token.json'
    token.write_text('{"token":"synthetic-secret","refresh_token":"synthetic-refresh"}', encoding='utf8')
    storage = Mock(token_path=token, credentials_path=tmp_path / 'credentials.json')
    storage.is_connected.return_value = True
    storage.get_user_info.return_value = {'email': 'test@example.invalid'}
    monkeypatch.setattr(server, 'GoogleDriveStorage', lambda: storage)
    result = asyncio.run(drive.get_drive_status())
    assert result['connected'] is True
    assert result['server_session_only'] is True
    assert 'token' not in result
    assert 'synthetic-secret' not in json.dumps(result)


@pytest.mark.parametrize('endpoint', ['get_drive_token_endpoint', 'restore_drive_session_endpoint'])
def test_browser_token_export_and_import_are_disabled(endpoint, monkeypatch):
    storage = Mock(side_effect=AssertionError('must not read/write authorization files'))
    monkeypatch.setattr(server, 'GoogleDriveStorage', storage)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(getattr(drive, endpoint)())
    assert exc.value.status_code == 410
    storage.assert_not_called()


def test_callback_redirect_has_no_authorization_content(tmp_path, monkeypatch):
    token = tmp_path / 'token.json'
    token.write_text('{"token":"synthetic-secret"}', encoding='utf8')
    storage = Mock(token_path=token)
    monkeypatch.setattr(server, 'GoogleDriveStorage', lambda: storage)
    monkeypatch.setattr(server, 'schedule_background_job', lambda coroutine: coroutine.close())
    result = asyncio.run(drive.drive_callback(code='synthetic-code', state='synthetic-state'))
    assert result.status_code == 303
    assert result.headers['location'] == '/?drive_connected=true'
    assert result.headers['cache-control'] == 'no-store'
    assert b'synthetic-secret' not in result.body
    assert token.read_text() == '{"token":"synthetic-secret"}'


def test_missing_callback_state_is_rejected_before_storage(monkeypatch):
    storage = Mock(side_effect=AssertionError('missing state'))
    monkeypatch.setattr(server, 'GoogleDriveStorage', storage)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(drive.drive_callback(code='synthetic-code'))
    assert exc.value.status_code == 400
    storage.assert_not_called()


def test_oauth_state_is_required_one_use_and_expires(tmp_path, monkeypatch):
    credentials = tmp_path / 'credentials.json'
    credentials.write_text('{"installed":{"client_id":"synthetic"}}', encoding='utf8')
    storage = drive_client.GoogleDriveStorage(str(credentials), str(tmp_path / 'token.json'))
    fake = Mock()
    fake.authorization_url.return_value = ('https://accounts.google.com/fake', 'expected-state')
    fake.credentials.to_json.return_value = '{"token":"synthetic-secret"}'
    monkeypatch.setattr(drive_client.InstalledAppFlow, 'from_client_secrets_file', Mock(return_value=fake))
    monkeypatch.setattr(drive_client, '_active_oauth_flows', {})
    monkeypatch.setattr(drive_client, '_oauth_flow_started_at', {}, raising=False)
    monkeypatch.setattr(drive_client, '_active_oauth_flow', None)
    clock = [1000.0]
    monkeypatch.setattr(drive_client.time, 'monotonic', lambda: clock[0])
    storage.get_authorization_url()
    for state in (None, 'unexpected-state'):
        with pytest.raises(ValueError):
            storage.exchange_code_for_token('code', state=state)
    fake.fetch_token.assert_not_called()
    storage.exchange_code_for_token('code', state='expected-state')
    fake.fetch_token.assert_called_once()
    with pytest.raises(ValueError):
        storage.exchange_code_for_token('code', state='expected-state')
    storage.get_authorization_url()
    clock[0] += 601
    with pytest.raises(ValueError):
        storage.exchange_code_for_token('code', state='expected-state')


def test_redirect_does_not_trust_forwarded_host_or_external_query(monkeypatch):
    from starlette.requests import Request
    monkeypatch.delenv('RENDER_EXTERNAL_URL', raising=False)
    request = Request({'type':'http', 'scheme':'http', 'server':('localhost',8080),
                       'path':'/api/auth/drive/login', 'query_string':b'',
                       'headers':[(b'host',b'localhost:8080'),(b'x-forwarded-host',b'unrelated.example'),
                                  (b'x-forwarded-proto',b'https')]})
    assert server.get_oauth_redirect_uri(request) == 'http://localhost:8080/oauth2callback'
    with pytest.raises(HTTPException) as exc:
        server.get_oauth_redirect_uri(request, 'https://unrelated.example/oauth2callback')
    assert exc.value.status_code == 400


def test_unhandled_errors_do_not_include_exception_or_traceback():
    try:
        raise RuntimeError('synthetic-private-key')
    except RuntimeError as error:
        response = asyncio.run(server.global_exception_handler(None, error))
    assert b'synthetic-private-key' not in response.body
    assert b'Traceback' not in response.body
