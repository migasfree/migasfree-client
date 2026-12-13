# Copyright (c) 2026 Jose Antonio Chavarría <jachavar@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""
Unit tests for migasfree_client.url_request module
"""

import errno
import json
from unittest.mock import MagicMock, patch

import pytest
import requests
import responses

from migasfree_client.url_request import StrictSSLCompatAdapter, UrlRequest


class TestUrlRequestInitialization:
    """Tests for UrlRequest initialization"""

    def test_init_default_parameters(self):
        """Test initialization with default parameters"""
        url_req = UrlRequest()
        assert url_req._debug is False
        assert url_req._proxy == ''
        assert url_req._cert is False

    def test_init_with_debug(self):
        """Test initialization with debug enabled"""
        url_req = UrlRequest(debug=True)
        assert url_req._debug is True

    def test_init_with_proxy(self):
        """Test initialization with proxy"""
        proxy = 'http://proxy.example.com:8080'
        url_req = UrlRequest(proxy=proxy)
        assert url_req._proxy == proxy

    def test_init_with_keys(self):
        """Test initialization with encryption keys"""
        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}
        url_req = UrlRequest(keys=keys)
        assert url_req._private_key == '/path/to/private.pem'
        assert url_req._public_key == '/path/to/public.pem'

    def test_init_with_cert(self):
        """Test initialization with SSL certificate"""
        cert_path = '/path/to/cert.pem'
        url_req = UrlRequest(cert=cert_path)
        assert url_req._cert == cert_path

    def test_init_with_project(self):
        """Test initialization with project name"""
        url_req = UrlRequest(project='test-project')
        assert url_req._project == 'test-project'

    def test_init_with_verify_hostname_default(self):
        """Test initialization with default verify_hostname=True"""
        url_req = UrlRequest()
        assert url_req._verify_hostname is True
        adapter = url_req.session.get_adapter('https://')
        assert adapter.verify_hostname is True

    def test_init_with_verify_hostname_disabled(self):
        """Test initialization with verify_hostname=False"""
        url_req = UrlRequest(verify_hostname=False)
        assert url_req._verify_hostname is False
        adapter = url_req.session.get_adapter('https://')
        assert adapter.verify_hostname is False

    def test_init_retries_exclude_post(self):
        """Test that retries are configured for idempotent methods only (POST excluded)"""
        url_req = UrlRequest()
        adapter = url_req.session.get_adapter('https://')
        retries = adapter.max_retries
        allowed = getattr(retries, 'allowed_methods', getattr(retries, 'method_whitelist', None))
        assert allowed is not None
        assert 'POST' not in allowed
        assert 'GET' in allowed
        for code in (500, 502, 503, 504):
            assert retries.is_retry('POST', code, has_retry_after=False) is False
            assert retries.is_retry('GET', code, has_retry_after=False) is True
        url_req.close()

    def test_init_retries_legacy_compatibility(self, monkeypatch):
        """Test fallback to method_whitelist when urllib3 < 1.26 raises TypeError on allowed_methods"""
        called_kwargs = {}

        class DummyRetry:
            def __init__(self, **kwargs):
                if 'allowed_methods' in kwargs:
                    raise TypeError("__init__() got an unexpected keyword argument 'allowed_methods'")
                called_kwargs.update(kwargs)

        monkeypatch.setattr('migasfree_client.url_request.Retry', DummyRetry)
        url_req = UrlRequest()
        assert 'method_whitelist' in called_kwargs
        assert 'POST' not in called_kwargs['method_whitelist']
        assert 'GET' in called_kwargs['method_whitelist']
        url_req.close()


class TestUrlRequestLifecycle:
    """Tests for UrlRequest lifecycle and resource management"""

    def test_close(self):
        """Test explicit close() closes underlying session"""
        url_req = UrlRequest()
        with patch.object(url_req.session, 'close') as mock_close:
            url_req.close()
            mock_close.assert_called_once()

    def test_context_manager(self):
        """Test using UrlRequest as a context manager"""
        with patch.object(UrlRequest, 'close') as mock_close:
            with UrlRequest():
                pass
            mock_close.assert_called_once()


class TestStrictSSLCompatAdapter:
    """Tests for StrictSSLCompatAdapter"""

    def test_adapter_ssl_context_verify_hostname_true(self):
        adapter = StrictSSLCompatAdapter(verify_hostname=True)
        ctx = adapter._build_ssl_context()
        assert ctx.check_hostname is True

    def test_adapter_ssl_context_verify_hostname_false(self):
        adapter = StrictSSLCompatAdapter(verify_hostname=False)
        ctx = adapter._build_ssl_context()
        assert ctx.check_hostname is False


class TestHttpRequests:
    """Tests for HTTP request operations"""

    @responses.activate
    def test_run_successful_request(self):
        """Test successful HTTP POST request"""
        url = 'http://example.com/api/endpoint'
        response_data = {'status': 'ok', 'message': 'Success'}

        responses.add(responses.POST, url + '/', json=response_data, status=200)

        url_req = UrlRequest()
        result = url_req.run(url, data='test data', safe=False)

        assert result == response_data

    @responses.activate
    def test_run_adds_trailing_slash(self):
        """Test that run() adds trailing slash to URL"""
        url = 'http://example.com/api/endpoint'

        responses.add(responses.POST, url + '/', json={'status': 'ok'}, status=200)

        url_req = UrlRequest()
        url_req.run(url, safe=False)

        assert len(responses.calls) == 1
        assert responses.calls[0].request.url == url + '/'

    @responses.activate
    def test_run_with_json_data(self):
        """Test request with JSON data"""
        url = 'http://example.com/api/endpoint'
        data = {'key': 'value', 'number': 123}

        responses.add(responses.POST, url + '/', json={'received': True}, status=200)

        url_req = UrlRequest()
        url_req.run(url, data=json.dumps(data), safe=False)

        # Verify request was made
        assert len(responses.calls) == 1

    @responses.activate
    def test_run_with_proxy(self):
        """Test request with proxy configuration"""
        url = 'http://example.com/api/endpoint'
        proxy = 'http://proxy.example.com:8080'

        responses.add(responses.POST, url + '/', json={'status': 'ok'}, status=200)

        url_req = UrlRequest(proxy=proxy)
        result = url_req.run(url, safe=False)

        assert result == {'status': 'ok'}

    @responses.activate
    def test_run_sets_user_agent(self):
        """Test that request sets custom user-agent"""
        url = 'http://example.com/api/endpoint'

        responses.add(responses.POST, url + '/', json={'status': 'ok'}, status=200)

        url_req = UrlRequest()
        url_req.run(url, safe=False)

        request = responses.calls[0].request
        assert 'migasfree-client' in request.headers['user-agent']

    @responses.activate
    def test_run_and_run_simple_redact_credentials_in_debug_logs(self, caplog):
        """Test run() and run_simple() redact password and token fields from DEBUG logs"""
        import logging

        url = 'http://example.com/api/endpoint'
        responses.add(responses.POST, url + '/', json={'status': 'ok'}, status=200)
        responses.add(responses.POST, url + '/', json={'status': 'ok'}, status=200)

        url_req = UrlRequest(debug=True)
        with caplog.at_level(logging.DEBUG, logger='migasfree_client'):
            url_req.run(url, data={'username': 'admin', 'password': 'run-secret-password'}, safe=False)
            url_req.run_simple(
                url + '/',
                data={'token': 'mtls-secret-token', 'password': 'p12-secret-password'},
                json_data={'password': 'json-secret-password'},
            )

        assert 'run-secret-password' not in caplog.text
        assert 'mtls-secret-token' not in caplog.text
        assert 'p12-secret-password' not in caplog.text
        assert 'json-secret-password' not in caplog.text


class TestErrorHandling:
    """Tests for error handling"""

    @responses.activate
    def test_run_connection_error(self):
        """Test handling of connection error"""
        url = 'http://example.com/api/endpoint'

        # We must use requests.exceptions.ConnectionError
        responses.add(
            responses.POST,
            url + '/',
            body=requests.exceptions.ConnectionError('Connection failed'),
        )

        url_req = UrlRequest()
        result = url_req.run(url, safe=False, exit_on_error=False)

        assert 'error' in result
        assert result['error']['code'] == errno.ECONNREFUSED

    @responses.activate
    def test_run_timeout_error(self):
        """Test handling of timeout error"""
        url = 'http://example.com/api/endpoint'

        # responses library doesn't directly support timeout simulation
        # We'll mock the requests.Session.request to raise ReadTimeout
        with patch('requests.Session.request') as mock_request:
            from requests.exceptions import ReadTimeout

            mock_request.side_effect = ReadTimeout('Request timed out')

            url_req = UrlRequest()
            result = url_req.run(url, safe=False, exit_on_error=False)

            assert 'error' in result
            assert result['error']['code'] == errno.ETIMEDOUT

    # ... (skipping other tests)

    @responses.activate
    def test_run_http_404_error(self):
        """Test handling of 404 error"""
        url = 'http://example.com/api/endpoint'

        responses.add(responses.POST, url + '/', json={'error': 'Not found'}, status=404)

        url_req = UrlRequest()
        result = url_req.run(url, safe=False, exit_on_error=False)

        assert 'error' in result
        assert result['error']['code'] == 404

    @responses.activate
    def test_run_http_500_error(self):
        """Test handling of 500 server error"""
        url = 'http://example.com/api/endpoint'

        responses.add(
            responses.POST,
            url + '/',
            json={'error': 'Internal server error'},
            status=500,
        )

        url_req = UrlRequest()
        result = url_req.run(url, safe=False, exit_on_error=False)

        assert 'error' in result
        assert result['error']['code'] == 500

    @responses.activate
    def test_run_http_401_unauthorized(self):
        """Test handling of 401 unauthorized error"""
        url = 'http://example.com/api/endpoint'

        responses.add(responses.POST, url + '/', json={'error': 'Unauthorized'}, status=401)

        url_req = UrlRequest()
        result = url_req.run(url, safe=False, exit_on_error=False)

        assert 'error' in result
        assert result['error']['code'] == 401


class TestSafeRequests:
    """Tests for encrypted/safe requests"""

    @responses.activate
    @patch('migasfree_client.url_request.wrap')
    @patch('migasfree_client.url_request.unwrap')
    def test_run_safe_request(self, mock_unwrap, mock_wrap):
        """Test safe (encrypted) request"""
        url = 'http://example.com/api/endpoint'
        data = {'message': 'secret'}
        wrapped_data = 'encrypted_data_here'
        response_data = {'msg': 'encrypted_response'}

        mock_wrap.return_value = wrapped_data
        mock_unwrap.return_value = {'status': 'ok'}

        responses.add(responses.POST, url + '/', json=response_data, status=200)

        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}
        url_req = UrlRequest(keys=keys, project='test')
        url_req.run(url, data=data, safe=True, exit_on_error=False)

        # Verify wrap was called
        mock_wrap.assert_called_once()
        # Verify unwrap was called with response
        mock_unwrap.assert_called_once()

    @responses.activate
    def test_run_safe_sets_content_type_json(self, private_key_path, public_key_path):
        """Test that safe request sets content-type to application/json"""
        url = 'http://example.com/api/endpoint'

        responses.add(responses.POST, url + '/', json={'msg': 'response'}, status=200)

        keys = {'private': private_key_path, 'public': public_key_path}

        with patch('migasfree_client.url_request.wrap', return_value='encrypted'):
            url_req = UrlRequest(keys=keys, project='test')
            url_req.run(url, data={'test': 'data'}, safe=True, exit_on_error=False)

            request = responses.calls[0].request
            assert request.headers['content-type'] == 'application/json'


class TestFileUpload:
    """Tests for file upload functionality"""

    @responses.activate
    @patch('migasfree_client.url_request.build_magic')
    def test_run_with_file_upload_streams_and_closes_handle(self, mock_magic, tmp_path):
        """Test file upload streams via open(..., 'rb') without loading full file with read_file and closes handle"""
        url = 'http://example.com/api/upload'
        test_file = tmp_path / 'test_file.txt'
        test_file.write_bytes(b'file content here')

        mock_magic_instance = MagicMock()
        mock_magic_instance.file.return_value = 'text/plain'
        mock_magic.return_value = mock_magic_instance

        responses.add(responses.POST, url + '/', json={'uploaded': True}, status=200)

        url_req = UrlRequest()
        opened = []
        orig_open = open

        def tracking_open(path, mode='r', *args, **kwargs):
            handle = orig_open(path, mode, *args, **kwargs)
            if str(path) == str(test_file) and 'b' in mode:
                opened.append(handle)
            return handle

        with patch('builtins.open', side_effect=tracking_open):
            result = url_req.run(url, data={}, upload_files=[str(test_file)], safe=False, exit_on_error=False)

        assert result == {'uploaded': True}
        assert len(opened) == 1
        assert opened[0].closed is True
        mock_magic_instance.file.assert_called_once_with(str(test_file))
        body = responses.calls[0].request.body
        assert b'file content here' in (body.to_string() if hasattr(body, 'to_string') else body)

    @patch('migasfree_client.url_request.build_magic')
    def test_prepare_upload_files_closes_opened_handles_on_error(self, mock_magic, tmp_path):
        """Test _prepare_upload_files closes already-opened handles if a subsequent file fails"""
        file1 = tmp_path / 'a.bin'
        file1.write_bytes(b'abc')
        missing = tmp_path / 'missing.bin'

        mock_magic_instance = MagicMock()
        mock_magic_instance.file.side_effect = ['application/octet-stream', FileNotFoundError('missing')]
        mock_magic.return_value = mock_magic_instance

        url_req = UrlRequest()
        opened = []
        orig_open = open

        def tracking_open(path, mode='r', *args, **kwargs):
            handle = orig_open(path, mode, *args, **kwargs)
            if str(path) == str(file1) and 'b' in mode:
                opened.append(handle)
            return handle

        with patch('builtins.open', side_effect=tracking_open), pytest.raises(FileNotFoundError):
            url_req._prepare_upload_files([str(file1), str(missing)], {}, False, {})

        assert len(opened) == 1
        assert opened[0].closed is True


class TestResponseProcessing:
    """Tests for response processing"""

    @responses.activate
    def test_evaluate_response_json(self):
        """Test evaluating JSON response"""
        url = 'http://example.com/api/endpoint'
        response_data = {'key': 'value', 'number': 42}

        responses.add(responses.POST, url + '/', json=response_data, status=200)

        url_req = UrlRequest()
        result = url_req.run(url, safe=False)

        assert result == response_data

    @responses.activate
    @patch('migasfree_client.url_request.unwrap')
    def test_evaluate_response_safe(self, mock_unwrap):
        """Test evaluating safe/encrypted response"""
        url = 'http://example.com/api/endpoint'
        decrypted_data = {'decrypted': 'data'}

        mock_unwrap.return_value = decrypted_data

        responses.add(responses.POST, url + '/', json={'msg': 'encrypted_message'}, status=200)

        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}

        with patch('migasfree_client.url_request.wrap', return_value='encrypted'):
            url_req = UrlRequest(keys=keys, project='test')
            result = url_req.run(url, data={}, safe=True, exit_on_error=False)

            assert result == decrypted_data

    @responses.activate
    @patch('migasfree_client.url_request.unwrap')
    def test_evaluate_response_safe_cryptographic_error_return_dict(self, mock_unwrap):
        """Test evaluating response with cryptographic error returns error dict when exit_on_error=False"""
        from migasfree_client.secure import InvalidSignatureError

        url = 'http://example.com/api/endpoint'
        mock_unwrap.side_effect = InvalidSignatureError('Invalid Signature')
        responses.add(responses.POST, url + '/', json={'msg': 'corrupted_message'}, status=200)

        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}
        with patch('migasfree_client.url_request.wrap', return_value='encrypted'):
            url_req = UrlRequest(keys=keys, project='test')
            result = url_req.run(url, data={}, safe=True, exit_on_error=False)

            assert isinstance(result, dict)
            assert 'error' in result
            assert result['error']['code'] == errno.EBADMSG
            assert 'Invalid Signature' in result['error']['info']

    @responses.activate
    @patch('migasfree_client.url_request.unwrap')
    def test_evaluate_response_safe_cryptographic_error_exit(self, mock_unwrap):
        """Test evaluating response with cryptographic error exits when exit_on_error=True"""
        from migasfree_client.secure import InvalidDataError

        url = 'http://example.com/api/endpoint'
        mock_unwrap.side_effect = InvalidDataError('Invalid Data')
        responses.add(responses.POST, url + '/', json={'msg': 'corrupted_message'}, status=200)

        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}
        with patch('migasfree_client.url_request.wrap', return_value='encrypted'):
            url_req = UrlRequest(keys=keys, project='test')
            with pytest.raises(SystemExit) as exc_info:
                url_req.run(url, data={}, safe=True, exit_on_error=True)

            assert exc_info.value.code == errno.EBADMSG

    @responses.activate
    def test_evaluate_response_safe_missing_msg_returns_error(self):
        """Test safe=True fails closed when response lacks 'msg' key (exit_on_error=False)"""
        url = 'http://example.com/api/endpoint'
        responses.add(responses.POST, url + '/', json={'install': ['malicious-pkg']}, status=200)

        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}
        with patch('migasfree_client.url_request.wrap', return_value='encrypted'):
            url_req = UrlRequest(keys=keys, project='test')
            result = url_req.run(url, data={}, safe=True, exit_on_error=False)

            assert isinstance(result, dict)
            assert 'error' in result
            assert result['error']['code'] == errno.EBADMSG

    @responses.activate
    def test_evaluate_response_safe_non_dict_exits(self):
        """Test safe=True fails closed when response is a non-dict JSON list (exit_on_error=True)"""
        url = 'http://example.com/api/endpoint'
        responses.add(responses.POST, url + '/', json=[{'prefix': 'P', 'code': 'echo evil'}], status=200)

        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}
        with patch('migasfree_client.url_request.wrap', return_value='encrypted'):
            url_req = UrlRequest(keys=keys, project='test')
            with pytest.raises(SystemExit) as exc_info:
                url_req.run(url, data={}, safe=True, exit_on_error=True)

            assert exc_info.value.code == errno.EBADMSG

    @responses.activate
    def test_error_response_unsigned_detail_on_safe_endpoint(self):
        """Test HTTP error with unsigned DRF detail body is still reported cleanly"""
        url = 'http://example.com/api/endpoint'
        responses.add(responses.POST, url + '/', json={'detail': 'Not found'}, status=404)

        keys = {'private': '/path/to/private.pem', 'public': '/path/to/public.pem'}
        with patch('migasfree_client.url_request.wrap', return_value='encrypted'):
            url_req = UrlRequest(keys=keys, project='test')
            result = url_req.run(url, data={}, safe=True, exit_on_error=False)

            assert result == {'error': {'info': 'Not found', 'code': 404}}

    @responses.activate
    def test_error_response_429_html_includes_retry_after_header(self):
        """Test HTTP 429 HTML response preserves Retry-After header in error dict"""
        url = 'http://example.com/manager/v1/public/synchronizations/availability'
        responses.add(
            responses.POST,
            url + '/',
            body='<html>429 Too Many Requests</html>',
            status=429,
            content_type='text/html',
            headers={'Retry-After': '75'},
        )

        url_req = UrlRequest()
        result = url_req.run(url, safe=False, exit_on_error=False)

        assert result == {'error': {'info': 'HTTP Error 429', 'code': 429, 'retry_after': '75'}}

    @responses.activate
    def test_error_response_429_json_includes_retry_after(self):
        """Test HTTP 429 JSON response exposes retry_after field in error dict"""
        url = 'http://example.com/manager/v1/public/synchronizations/availability'
        responses.add(
            responses.POST,
            url + '/',
            json={'status': 'saturated', 'retry_after': 60},
            status=429,
        )

        url_req = UrlRequest()
        result = url_req.run(url, safe=False, exit_on_error=False)

        assert result['error']['code'] == 429
        assert result['error']['retry_after'] == 60

    @responses.activate
    def test_run_handles_invalid_json_200_and_restores_state(self):
        """Test run() handles non-JSON 200 response gracefully and restores per-request state"""
        url = 'http://example.com/api/endpoint'
        responses.add(responses.POST, url + '/', body='<html>gateway</html>', status=200, content_type='text/html')

        url_req = UrlRequest(debug=False)
        result = url_req.run(url, safe=False, exit_on_error=False, debug=True)

        assert isinstance(result, dict)
        assert result['error']['code'] == errno.EBADMSG
        assert url_req._debug is False


class TestUtilityMethods:
    """Tests for utility methods"""

    @patch('os.path.exists', return_value=False)
    @patch('os.makedirs')
    def test_check_tmp_path_creates_directory(self, mock_makedirs, mock_exists):
        """Test _check_tmp_path creates directory if it doesn't exist"""
        result = UrlRequest._check_tmp_path()

        mock_makedirs.assert_called_once()
        assert result is True

    @patch('os.path.exists', return_value=True)
    def test_check_tmp_path_exists(self, mock_exists):
        """Test _check_tmp_path when directory already exists"""
        result = UrlRequest._check_tmp_path()

        assert result is True

    @patch('os.path.exists', return_value=False)
    @patch('os.makedirs', side_effect=OSError('Permission denied'))
    def test_check_tmp_path_fails(self, mock_makedirs, mock_exists):
        """Test _check_tmp_path returns False on error"""
        result = UrlRequest._check_tmp_path()

        assert result is False


class TestMtlsSupport:
    """Tests for mTLS client certificate support"""

    def test_init_with_mtls_cert(self):
        """Test initialization with mTLS certificate paths"""
        mtls_cert = '/path/to/mtls/cert.pem'
        mtls_key = '/path/to/mtls/key.pem'

        url_req = UrlRequest(mtls_cert=mtls_cert, mtls_key=mtls_key)

        assert url_req._mtls_cert == mtls_cert
        assert url_req._mtls_key == mtls_key

    def test_init_with_mtls_cert_only(self):
        """Test initialization with only mTLS cert (no key)"""
        mtls_cert = '/path/to/mtls/cert.pem'

        url_req = UrlRequest(mtls_cert=mtls_cert)

        assert url_req._mtls_cert == mtls_cert
        assert url_req._mtls_key is None

    @responses.activate
    @patch('os.access')
    @patch('requests.Session.request')
    def test_run_with_mtls_cert(self, mock_request, mock_access):
        """Test that requests include mTLS client certificate when configured"""
        mock_access.return_value = True
        url = 'https://example.com/api/endpoint'
        mtls_cert = '/path/to/mtls/cert.pem'
        mtls_key = '/path/to/mtls/key.pem'

        # Mock the response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'status': 'ok'}
        mock_request.return_value = mock_response

        url_req = UrlRequest(mtls_cert=mtls_cert, mtls_key=mtls_key)
        url_req.run(url, safe=False)

        # Verify request was made with cert parameter
        assert mock_request.called
        call_kwargs = mock_request.call_args[1]
        assert 'cert' in call_kwargs
        assert call_kwargs['cert'] == (mtls_cert, mtls_key)

    @responses.activate
    @patch('requests.Session.request')
    def test_run_without_mtls_cert(self, mock_request):
        """Test that requests without mTLS configured use None for cert"""
        url = 'https://example.com/api/endpoint'

        # Mock the response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'status': 'ok'}
        mock_request.return_value = mock_response

        url_req = UrlRequest()
        url_req.run(url, safe=False)

        # Verify request was made with cert=None
        assert mock_request.called
        call_kwargs = mock_request.call_args[1]
        assert 'cert' in call_kwargs
        assert call_kwargs['cert'] is None

    def test_build_proxies_adds_default_scheme_and_preserves_existing(self):
        assert UrlRequest()._build_proxies() is None
        assert UrlRequest(proxy='proxy.example.com:3128')._build_proxies() == {
            'http': 'http://proxy.example.com:3128',
            'https': 'http://proxy.example.com:3128',
        }
        assert UrlRequest(proxy='https://proxy.example.com:8443')._build_proxies() == {
            'http': 'https://proxy.example.com:8443',
            'https': 'https://proxy.example.com:8443',
        }
