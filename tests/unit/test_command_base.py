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
Tests for MigasFreeCommand base class functionality.
"""

import errno
import os
import ssl
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from migasfree_client import settings
from migasfree_client.command import MigasFreeCommand


class TestMigasFreeCommandBase(unittest.TestCase):
    """Tests for MigasFreeCommand base class"""

    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    def setUp(self, mock_log_config, mock_config, mock_root):
        test_tmp = tempfile.gettempdir()
        with patch('migasfree_client.settings.TMP_PATH', test_tmp), patch(
            'migasfree_client.settings.CONF_FILE', os.path.join(test_tmp, 'migasfree.conf')
        ), patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ):
            self.cmd = MigasFreeCommand()
            self.cmd._url_base = 'http://localhost'
            self.cmd._url_request = MagicMock()
            # Initialize missing attributes normally set during _init_command
            self.cmd.migas_ssl_cert = False
            self.cmd._mtls_cert = None
            self.cmd._mtls_key = None
            self.cmd._ca_cert = None

    def test_api_endpoint(self):
        """Test API endpoint construction"""
        endpoint = self.cmd.api_endpoint('/api/v1/test/')
        self.assertEqual(endpoint, 'http://localhost/api/v1/test/')

    def test_verify_hostname_default(self):
        """Test verify_hostname default value is True"""
        self.assertTrue(self.cmd.migas_verify_hostname)

    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.command.logging.config.dictConfig')
    def test_verify_hostname_override(self, mock_log_config, mock_root):
        """Test verify_hostname override via environment variable and config"""
        test_tmp = tempfile.gettempdir()
        with patch('migasfree_client.settings.TMP_PATH', test_tmp), patch(
            'migasfree_client.settings.CONF_FILE', os.path.join(test_tmp, 'migasfree.conf')
        ), patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ), patch.dict(os.environ, {'MIGASFREE_CLIENT_VERIFY_HOSTNAME': 'False'}):
            cmd = MigasFreeCommand()
            self.assertFalse(cmd.migas_verify_hostname)

    @patch('sys.stderr')
    @patch('sys.exit')
    def test_check_user_is_root_fail(self, mock_exit, mock_stderr):
        """Test root check failure"""
        with patch('migasfree_client.utils.is_root_user', return_value=False):
            self.cmd._check_user_is_root()
            mock_exit.assert_called_with(errno.EACCES)

    @patch('migasfree_client.command.utils.is_windows', return_value=False)
    def test_operation_ok(self, mock_win):
        """Test operation_ok console output"""
        self.cmd.console = MagicMock()
        self.cmd.operation_ok('Success')
        self.cmd.console.print.assert_called()

    @patch('migasfree_client.command.utils.is_windows', return_value=False)
    def test_operation_failed(self, mock_win):
        """Test operation_failed console output"""
        self.cmd.error_console = MagicMock()
        self.cmd.operation_failed('Failure')
        self.cmd.error_console.print.assert_called()

    @patch('migasfree_client.mixins.config.UrlRequest')
    def test_init_url_request(self, mock_url_request_class):
        """Test URL request object initialization"""
        self.cmd.migas_proxy = 'http://proxy:8080'
        self.cmd._init_url_request()

        mock_url_request_class.assert_called_once()
        kwargs = mock_url_request_class.call_args[1]
        self.assertEqual(kwargs['proxy'], 'http://proxy:8080')
        self.assertEqual(kwargs['project'], 'test-project')

    @patch('migasfree_client.command.utils.write_file', return_value=True)
    def test_write_key_file_success(self, mock_write):
        """Test saving keys to disk"""
        self.cmd.console = MagicMock()
        result = self.cmd._write_key_file('key.pri', 'content')
        self.assertTrue(result)
        mock_write.assert_called_once()
        self.assertEqual(mock_write.call_args[1].get('mode'), 0o600)

    @patch('migasfree_client.command.utils.write_file', return_value=True)
    def test_write_key_file_public_key_no_mode(self, mock_write):
        """Test saving public key does not enforce 0o600 mode"""
        self.cmd.console = MagicMock()
        result = self.cmd._write_key_file('key.pub', 'content')
        self.assertTrue(result)
        mock_write.assert_called_once()
        self.assertIsNone(mock_write.call_args[1].get('mode'))

    def test_handle_response_success(self):
        """Test handling successful API response"""
        self.cmd.console = MagicMock()
        response = {'status': 'ok', 'data': 'some-data'}
        result = self.cmd._handle_response(response)
        self.assertEqual(result, response)

    @patch('migasfree_client.command.utils.is_windows', return_value=False)
    @patch('sys.exit')
    def test_handle_response_error(self, mock_exit, mock_win):
        """Test handling API response with error"""
        self.cmd.error_console = MagicMock()
        response = {'error': {'info': 'API Error', 'code': 404}}
        self.cmd._handle_response(response)
        mock_exit.assert_called_with(errno.ENODATA)

    def test_get_computer_id_success(self):
        """Test fetching computer ID from server"""
        self.cmd._url_request.run.return_value = 999
        with patch.object(self.cmd, '_get_keys_path', return_value='/tmp'), patch(
            'os.path.isfile', return_value=True
        ), patch.object(self.cmd, 'api_endpoint', return_value='http://api'), patch(
            'migasfree_client.utils.get_hardware_uuid', return_value='uuid'
        ):
            self.cmd.get_computer_id()
            self.assertEqual(self.cmd._computer_id, 999)

    @patch('builtins.open', new_callable=unittest.mock.mock_open)
    def test_write_error(self, mock_open):
        """Test writing error message to file"""
        self.cmd.ERROR_FILE = '/tmp/errors'
        self.cmd._write_error('Some error')
        mock_open.assert_called_once()

    @patch('os.path.isdir', return_value=True)
    def test_check_path_exists(self, mock_isdir):
        """Test check_path returns True if directory exists"""
        self.assertTrue(self.cmd._check_path('/some/dir'))

    @patch('os.path.isdir', return_value=False)
    @patch('os.makedirs')
    def test_check_path_creates(self, mock_makedirs, mock_isdir):
        """Test check_path creates directory if missing"""
        self.assertTrue(self.cmd._check_path('/new/dir'))
        mock_makedirs.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.command.mtls.import_mtls_certificate')
    def test_cmd_import_mtls_success(self, mock_import, mock_exit):
        """Test cmd_import_mtls successful execution"""
        mock_import.return_value = {'success': True, 'message': 'Imported successfully'}
        with patch.object(self.cmd, '_check_user_is_root'), patch.object(self.cmd, 'operation_ok'):
            self.cmd.cmd_import_mtls('cert.tar')
            mock_import.assert_called_once_with('cert.tar', self.cmd.migas_server)
            mock_exit.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.command.mtls.import_mtls_certificate')
    def test_cmd_import_mtls_with_server(self, mock_import, mock_exit):
        """Test cmd_import_mtls with explicit server passed"""
        mock_import.return_value = {'success': True, 'message': 'Imported successfully'}
        with patch.object(self.cmd, '_check_user_is_root'), patch.object(self.cmd, 'operation_ok'):
            self.cmd.cmd_import_mtls('cert.tar', server='custom.migasfree.org')
            mock_import.assert_called_once_with('cert.tar', 'custom.migasfree.org')
            mock_exit.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.command.mtls.import_mtls_certificate')
    def test_cmd_import_mtls_failure(self, mock_import, mock_exit):
        """Test cmd_import_mtls failure handling"""
        mock_import.return_value = {'success': False, 'message': 'Import failed'}
        with patch.object(self.cmd, '_check_user_is_root'), patch.object(self.cmd, 'operation_failed'):
            self.cmd.cmd_import_mtls('cert.tar')
            mock_import.assert_called_once_with('cert.tar', self.cmd.migas_server)
            mock_exit.assert_called_with(errno.EPERM)

    def test_ssl_cert_http_protocol(self):
        """Test _ssl_cert does not fetch certificates over HTTP"""
        self.cmd.migas_protocol = 'http'
        self.cmd.migas_ssl_cert = True
        self.cmd._ssl_cert()
        self.assertFalse(self.cmd.migas_ssl_cert)

    @patch('ssl.get_server_certificate', return_value='-----BEGIN CERTIFICATE-----\nFAKE\n-----END CERTIFICATE-----')
    @patch('migasfree_client.mixins.config.utils.write_file', return_value=True)
    def test_ssl_cert_https_success(self, mock_write_file, mock_get_cert):
        """Test _ssl_cert fetches and saves certificate over HTTPS"""
        self.cmd.migas_protocol = 'https'
        self.cmd.migas_server = 'migas.example.com'
        self.cmd.migas_port = 443

        self.cmd._ssl_cert()

        mock_get_cert.assert_called_once_with(('migas.example.com', 443))
        mock_write_file.assert_called_once_with(
            settings.CERT_FILE, '-----BEGIN CERTIFICATE-----\nFAKE\n-----END CERTIFICATE-----'
        )
        self.assertEqual(self.cmd.migas_ssl_cert, settings.CERT_FILE)

    @patch('ssl.get_server_certificate')
    @patch('os.path.isfile', return_value=True)
    def test_ssl_cert_https_ssl_error_keeps_existing(self, mock_isfile, mock_get_cert):
        """Test _ssl_cert keeps existing certificate if ssl.SSLError occurs"""
        mock_get_cert.side_effect = ssl.SSLError('Handshake failed')
        self.cmd.migas_protocol = 'https'
        self.cmd.migas_server = 'migas.example.com'
        self.cmd.migas_port = 443

        self.cmd._ssl_cert()

        self.assertEqual(self.cmd.migas_ssl_cert, settings.CERT_FILE)

    @patch('ssl.get_server_certificate')
    @patch('sys.exit')
    def test_ssl_cert_https_os_error_exits(self, mock_exit, mock_get_cert):
        """Test _ssl_cert reports failure and exits on network OSError"""
        mock_get_cert.side_effect = OSError('Connection refused')
        self.cmd.migas_protocol = 'https'
        self.cmd.migas_server = 'migas.example.com'
        self.cmd.migas_port = 443

        with patch.object(self.cmd, 'operation_failed') as mock_failed:
            self.cmd._ssl_cert()
            mock_failed.assert_called_once()
            mock_exit.assert_called_once_with(errno.ECONNREFUSED)


if __name__ == '__main__':
    unittest.main()
