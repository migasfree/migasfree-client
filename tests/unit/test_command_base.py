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

    @patch('migasfree_client.command.UrlRequest')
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
        ), patch('migasfree_client.utils.get_hardware_uuid', return_value='uuid'):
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

    def test_ssl_cert_http_protocol(self):
        """Test _ssl_cert does not fetch certificates over HTTP"""
        self.cmd.migas_protocol = 'http'
        self.cmd.migas_ssl_cert = True
        self.cmd._ssl_cert()
        self.assertFalse(self.cmd.migas_ssl_cert)

    @patch('ssl.get_server_certificate', return_value='-----BEGIN CERTIFICATE-----\nFAKE\n-----END CERTIFICATE-----')
    @patch('migasfree_client.command.utils.write_file', return_value=True)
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

    @unittest.skipIf(os.name == 'nt', 'POSIX hook permission test')
    def test_execute_path_uses_list_and_skips_unsafe_entries(self):
        """Test _execute_path passes [file_path] without shell and skips unsafe entries"""
        with tempfile.TemporaryDirectory() as hook_dir:
            valid_hook = os.path.join(hook_dir, '10-valid.sh')
            hidden_hook = os.path.join(hook_dir, '.hidden.sh')
            non_exec = os.path.join(hook_dir, '20-nonexec.txt')
            world_writable = os.path.join(hook_dir, '30-worldwritable.sh')
            sub_dir = os.path.join(hook_dir, '40-subdir')
            symlink_hook = os.path.join(hook_dir, '50-symlink.sh')

            for p in (valid_hook, hidden_hook, non_exec, world_writable):
                with open(p, 'w') as f:
                    f.write('#!/bin/sh\nexit 0\n')

            os.chmod(valid_hook, 0o755)
            os.chmod(hidden_hook, 0o755)
            os.chmod(non_exec, 0o644)
            os.chmod(world_writable, 0o777)
            os.makedirs(sub_dir)
            os.symlink(valid_hook, symlink_hook)

            with patch('migasfree_client.command.utils.execute', return_value=(0, '', '')) as mock_exec, patch.object(
                self.cmd, '_show_message'
            ), patch.object(self.cmd, 'operation_ok'):
                self.cmd._execute_path(hook_dir)

            mock_exec.assert_called_once_with([valid_hook], verbose=True, interactive=False)

    def test_save_sign_keys_ignores_arbitrary_server_filenames(self):
        """Test _save_sign_keys strictly allowlists server key names and ignores traversal keys"""
        self.cmd.auto_register_user = 'auto'
        malicious_response = {
            '../../../../etc/cron.d/pwn': '* * * * * root id\n',
            'migasfree-server.pub': 'PUBLIC_KEY_DATA',
            'migasfree-client.pri': 'PRIVATE_KEY_DATA',
        }
        self.assertIsNone(self.cmd._get_key_filename('../../../../etc/cron.d/pwn'))

        with patch.object(self.cmd, '_fetch_sign_keys', return_value=malicious_response), patch.object(
            self.cmd, '_check_path', return_value=True
        ), patch.object(self.cmd, '_write_key_file') as mock_write_key:
            result = self.cmd._save_sign_keys('auto', 'pass')

        self.assertTrue(result)
        written_names = {call.args[0] for call in mock_write_key.call_args_list}
        self.assertEqual(written_names, {self.cmd.PUBLIC_KEY, self.cmd.PRIVATE_KEY})

    def test_save_sign_keys_fails_when_expected_keys_missing(self):
        """Test _save_sign_keys returns False if server response omits required keys"""
        self.cmd.auto_register_user = 'auto'
        with patch.object(self.cmd, '_fetch_sign_keys', return_value={'unexpected.key': 'DATA'}), patch.object(
            self.cmd, '_check_path', return_value=True
        ), patch.object(self.cmd, '_write_key_file') as mock_write_key, patch.object(self.cmd, 'operation_failed'):
            result = self.cmd._save_sign_keys('auto', 'pass')

        self.assertFalse(result)
        mock_write_key.assert_not_called()

    @patch('migasfree_client.command.utils.write_file')
    @patch('sys.exit', side_effect=SystemExit(errno.EINVAL))
    def test_write_key_file_rejects_traversal_filename(self, mock_exit, mock_write):
        """Test _write_key_file rejects path separators or '..' in filename"""
        with patch.object(self.cmd, 'operation_failed'), self.assertRaises(SystemExit) as ctx:
            self.cmd._write_key_file('../evil.pri', 'content')

        self.assertEqual(ctx.exception.code, errno.EINVAL)
        mock_write.assert_not_called()

    @patch('migasfree_client.command.utils.get_hardware_uuid', return_value='hw-uuid')
    @patch('migasfree_client.command.mtls.get_mtls_credentials', return_value=('cert.pem', 'key.pem', 'ca.pem'))
    @patch('migasfree_client.command.mtls.fetch_and_install_mtls_certificate', return_value={'success': True})
    def test_fetch_mtls_certificates_enables_mtls_and_forwards_credentials(self, mock_fetch, mock_creds, mock_uuid):
        """Test _fetch_mtls_certificates enables mTLS even with verbose=True and passes credentials"""
        self.cmd.migas_protocol = 'http'
        self.cmd.migas_server = 'migas.example.com'
        self.cmd.migas_port = ''
        self.cmd._init_url_base()

        with patch.object(self.cmd, 'operation_ok') as mock_ok, patch.object(
            self.cmd, '_enable_mtls', wraps=self.cmd._enable_mtls
        ) as mock_enable:
            self.cmd._fetch_mtls_certificates(username='admin', password='secret')

        mock_enable.assert_called_once()
        self.assertEqual(self.cmd.migas_protocol, 'https')
        self.assertEqual(self.cmd._url_base, 'https://migas.example.com')
        mock_ok.assert_called_once()
        self.assertEqual(mock_fetch.call_args[1]['username'], 'admin')
        self.assertEqual(mock_fetch.call_args[1]['password'], 'secret')

    @patch('migasfree_client.command.utils.is_root_user', return_value=True)
    @patch('migasfree_client.command.logging.config.dictConfig')
    def test_init_redacts_packager_password_and_proxy_in_debug_logs(self, mock_log_config, mock_root):
        """Test MigasFreeCommand.__init__ masks packager password and proxy credentials in debug logs"""

        def fake_get_config(_conf, section):
            if section == 'client':
                return {'server': 'migas.example.com', 'proxy': 'http://alice:proxysecret@proxy.local:3128'}
            if section == 'packager':
                return {'user': 'pkguser', 'password': 'super-secret-packager-password'}
            return {}

        with patch('migasfree_client.utils.get_config', side_effect=fake_get_config), patch(
            'migasfree_client.utils.get_mfc_project', return_value='test-project'
        ), patch('migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'), self.assertLogs(
            'migasfree_client', level='DEBUG'
        ) as logs:
            MigasFreeCommand()

        joined_logs = '\n'.join(logs.output)
        self.assertNotIn('super-secret-packager-password', joined_logs)
        self.assertNotIn('proxysecret', joined_logs)
        self.assertIn('***', joined_logs)

    @unittest.skipIf(os.name == 'nt', 'POSIX file mode test')
    def test_secure_rotating_file_handler_enforces_0600_on_rollover(self):
        """Test SecureRotatingFileHandler preserves 0600 permissions on open and rollover"""
        from migasfree_client.command import SecureRotatingFileHandler

        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, 'migasfree.log')
            handler = SecureRotatingFileHandler(log_path, maxBytes=10, backupCount=2)
            try:
                self.assertEqual(os.stat(log_path).st_mode & 0o777, 0o600)
                handler.doRollover()
                self.assertEqual(os.stat(log_path).st_mode & 0o777, 0o600)
            finally:
                handler.close()

    def test_resolve_password_stdin(self):
        """Test _resolve_password reads password from stdin when password_stdin=True"""
        import io

        args = MagicMock(password_stdin=True, password=None)
        with patch('sys.stdin', io.StringIO('stdin-secret\r\n')):
            self.assertEqual(MigasFreeCommand._resolve_password(args), 'stdin-secret')

    @patch('migasfree_client.command.utils.execute')
    @patch('migasfree_client.command.shutil.which', side_effect=lambda cmd: '/usr/bin/apt' if cmd == 'apt' else None)
    def test_search_pms_uses_shutil_which(self, mock_which, mock_execute):
        """Test _search_pms resolves PMS via shutil.which without spawning subprocesses"""
        self.assertEqual(MigasFreeCommand._search_pms(), 'Apt')
        mock_execute.assert_not_called()
        mock_which.assert_called()


if __name__ == '__main__':
    unittest.main()
