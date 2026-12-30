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

import errno
from unittest.mock import MagicMock, patch

import pytest

from migasfree_client.cli.keys import MigasFreeRemoveKeys
from migasfree_client.cli.mtls import MigasFreeImportMtls
from migasfree_client.cli.network import MigasFreeNetwork
from migasfree_client.cli.register import MigasFreeRegister
from migasfree_client.cli.session import MigasFreeSession
from migasfree_client.cli.version import MigasFreeVersion
from migasfree_client.utils import ALL_OK


class TestCliSubcommands:
    @patch('sys.exit', side_effect=SystemExit)
    def test_version_run_normal(self, mock_exit):
        cmd = MigasFreeVersion()
        cmd.console = MagicMock()
        cmd._show_config_options = MagicMock()

        args = MagicMock()
        args.quiet = False

        with pytest.raises(SystemExit):
            cmd.run(args)
        cmd._show_config_options.assert_called_once()
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    def test_version_run_quiet(self, mock_exit):
        cmd = MigasFreeVersion()
        cmd.console = MagicMock()

        args = MagicMock()
        args.quiet = True

        with pytest.raises(SystemExit):
            cmd.run(args)
        cmd.console.print.assert_called_once()
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.network.get_network_info')
    def test_network_run_plain(self, mock_get_net, mock_exit):
        mock_get_net.return_value = {'net': '192.168.1.0', 'netmask': '255.255.255.0', 'ip': '192.168.1.50'}
        cmd = MigasFreeNetwork()
        cmd.console = MagicMock()

        args = MagicMock()
        args.json = False

        with pytest.raises(SystemExit):
            cmd.run(args)
        assert cmd.console.print.call_count >= 3
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.network.get_network_info')
    def test_network_run_json(self, mock_get_net, mock_exit):
        mock_get_net.return_value = {'net': '192.168.1.0', 'netmask': '255.255.255.0', 'ip': '192.168.1.50'}
        cmd = MigasFreeNetwork()
        cmd.console = MagicMock()

        args = MagicMock()
        args.json = True

        with pytest.raises(SystemExit):
            cmd.run(args)
        cmd.console.print.assert_called_once_with(
            '{"network": "192.168.1.0", "mask": "255.255.255.0", "ip_address": "192.168.1.50"}',
            soft_wrap=True,
            markup=False,
        )
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('shutil.rmtree')
    def test_remove_keys_run_success(self, mock_rmtree, mock_exit):
        cmd = MigasFreeRemoveKeys()
        cmd.console = MagicMock()
        cmd._check_user_is_root = MagicMock()
        cmd._get_keys_path = MagicMock(return_value='/tmp/keys')

        args = MagicMock()
        args.all = False
        args.debug = False
        args.quiet = False

        with pytest.raises(SystemExit):
            cmd.run(args)
        mock_rmtree.assert_called_once_with('/tmp/keys')
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('shutil.rmtree')
    def test_remove_keys_run_not_found(self, mock_rmtree, mock_exit):
        mock_rmtree.side_effect = FileNotFoundError()
        cmd = MigasFreeRemoveKeys()
        cmd.console = MagicMock()
        cmd._check_user_is_root = MagicMock()
        cmd._get_keys_path = MagicMock(return_value='/tmp/keys')

        args = MagicMock()
        args.all = False
        args.debug = False
        args.quiet = False

        with pytest.raises(SystemExit):
            cmd.run(args)
        mock_exit.assert_called_once_with(errno.EACCES)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('shutil.rmtree')
    def test_remove_keys_run_error(self, mock_rmtree, mock_exit):
        mock_rmtree.side_effect = PermissionError('Permission denied')
        cmd = MigasFreeRemoveKeys()
        cmd.console = MagicMock()
        cmd._check_user_is_root = MagicMock()
        cmd._get_keys_path = MagicMock(return_value='/tmp/keys')

        args = MagicMock()
        args.all = False
        args.debug = True
        args.quiet = False
        args.json = False

        with patch('migasfree_client.command.set_debug_log_level') as mock_set_debug:
            with pytest.raises(SystemExit):
                cmd.run(args)
            mock_set_debug.assert_called_once()
        assert cmd._debug is True
        mock_exit.assert_called_once_with(errno.EPERM)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.network.get_network_info')
    def test_network_run_quiet(self, mock_get_net, mock_exit):
        mock_get_net.return_value = {'net': '192.168.1.0', 'netmask': '255.255.255.0', 'ip': '192.168.1.50'}
        cmd = MigasFreeNetwork()
        cmd.console = MagicMock()

        args = MagicMock()
        args.json = False
        args.quiet = True
        args.debug = True

        with patch('migasfree_client.command.set_debug_log_level') as mock_set_debug:
            with pytest.raises(SystemExit):
                cmd.run(args)
            mock_set_debug.assert_called_once()
        cmd.console.print.assert_not_called()
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.session.utils.get_user_info')
    @patch('migasfree_client.cli.session.utils.get_user_display_graphic', return_value=':0')
    @patch('migasfree_client.cli.session.utils.get_graphic_user', return_value='alice')
    @patch('migasfree_client.cli.session.utils.get_graphic_pid', return_value=['1234', 'gnome-session'])
    def test_session_run_json(self, mock_pid, mock_user, mock_display, mock_info, mock_exit):
        mock_info.return_value = {
            'name': 'alice',
            'uid': 1000,
            'gid': 1000,
            'fullname': 'Alice Smith',
            'home': '/home/alice',
            'shell': '/bin/bash',
        }
        cmd = MigasFreeSession()
        cmd.console = MagicMock()

        args = MagicMock()
        args.json = True
        args.quiet = False
        args.debug = False

        with pytest.raises(SystemExit):
            cmd.run(args)
        cmd.console.print.assert_called_once_with(
            '{"user": "alice", "fullname": "Alice Smith", "uid": 1000, "gid": 1000, '
            '"home": "/home/alice", "shell": "/bin/bash", "display": ":0"}',
            soft_wrap=True,
            markup=False,
        )
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.session.utils.get_user_info', return_value=False)
    @patch('migasfree_client.cli.session.utils.get_graphic_pid', return_value=[None, None])
    def test_session_run_no_graphic_fallback_and_plain(self, mock_pid, mock_info, mock_exit):
        cmd = MigasFreeSession()
        cmd.console = MagicMock()

        args = MagicMock()
        args.json = False
        args.quiet = False
        args.debug = False

        with patch.dict('os.environ', {'USERNAME': 'winuser'}, clear=True), pytest.raises(SystemExit):
            cmd.run(args)
        mock_info.assert_called_once_with('winuser')
        assert cmd.console.print.call_count == 8
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.session.utils.get_user_info', return_value=False)
    @patch('migasfree_client.cli.session.utils.get_graphic_pid', return_value=[None, None])
    def test_session_run_quiet(self, mock_pid, mock_info, mock_exit):
        cmd = MigasFreeSession()
        cmd.console = MagicMock()

        args = MagicMock()
        args.json = False
        args.quiet = True
        args.debug = False

        with patch.dict('os.environ', {}, clear=True), pytest.raises(SystemExit):
            cmd.run(args)
        cmd.console.print.assert_not_called()
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.mtls.mtls.import_mtls_certificate')
    def test_import_mtls_success(self, mock_import, mock_exit):
        mock_import.return_value = {'success': True, 'message': 'Imported successfully'}
        cmd = MigasFreeImportMtls()
        cmd._check_user_is_root = MagicMock()
        cmd._show_message = MagicMock()
        cmd.operation_ok = MagicMock()

        args = MagicMock()
        args.cert_file = 'cert.tar'
        args.server = None

        with pytest.raises(SystemExit):
            cmd.run(args)
        mock_import.assert_called_once_with('cert.tar', cmd.migas_server)
        cmd.operation_ok.assert_called_once_with('Imported successfully')
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.mtls.mtls.import_mtls_certificate')
    def test_import_mtls_with_server(self, mock_import, mock_exit):
        mock_import.return_value = {'success': True, 'message': 'Imported successfully'}
        cmd = MigasFreeImportMtls()
        cmd._check_user_is_root = MagicMock()
        cmd._show_message = MagicMock()
        cmd.operation_ok = MagicMock()

        args = MagicMock()
        args.cert_file = 'cert.tar'
        args.server = 'custom.migasfree.org'

        with pytest.raises(SystemExit):
            cmd.run(args)
        mock_import.assert_called_once_with('cert.tar', 'custom.migasfree.org')
        mock_exit.assert_called_once_with(ALL_OK)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.mtls.mtls.import_mtls_certificate')
    def test_import_mtls_failure(self, mock_import, mock_exit):
        mock_import.return_value = {'success': False, 'message': 'Import failed'}
        cmd = MigasFreeImportMtls()
        cmd._check_user_is_root = MagicMock()
        cmd._show_message = MagicMock()
        cmd.operation_failed = MagicMock()

        args = MagicMock()
        args.cert_file = 'cert.tar'
        args.server = None

        with pytest.raises(SystemExit):
            cmd.run(args)
        cmd.operation_failed.assert_called_once_with('Import failed')
        mock_exit.assert_called_once_with(errno.EPERM)

    @patch('migasfree_client.cli.register.lock_file_context')
    def test_register_run(self, mock_lock):
        cmd = MigasFreeRegister()
        cmd._check_user_is_root = MagicMock()
        cmd._init_command = MagicMock()
        cmd._show_config_options = MagicMock()
        cmd.register_computer = MagicMock()

        args = MagicMock()
        args.user = 'user1'
        args.password = 'pass1'
        args.assume_yes = True
        args.quiet = True
        args.debug = False

        cmd.run(args)
        cmd.register_computer.assert_called_once_with('user1', 'pass1', True)

    def test_register_computer_auto_success(self):
        cmd = MigasFreeRegister()
        cmd._auto_register = MagicMock(return_value=True)
        cmd.operation_ok = MagicMock()
        cmd._show_message = MagicMock()
        cmd._fetch_mtls_certificates = MagicMock()

        cmd.register_computer(assume_yes=True)
        cmd._auto_register.assert_called_once()
        cmd.operation_ok.assert_called_once_with('Computer registered at server')
        cmd._fetch_mtls_certificates.assert_called_once()

    def test_register_computer_manual_passes_credentials_to_fetch_mtls(self):
        cmd = MigasFreeRegister()
        cmd._auto_register = MagicMock(return_value=False)
        cmd._save_sign_keys = MagicMock(return_value=True)
        cmd._save_computer = MagicMock(return_value=42)
        cmd.operation_ok = MagicMock()
        cmd._show_message = MagicMock()
        cmd._fetch_mtls_certificates = MagicMock()

        cmd.register_computer(user='admin', pwd='secret', assume_yes=True)

        cmd._save_sign_keys.assert_called_once_with('admin', 'secret')
        cmd._save_computer.assert_called_once_with('admin', 'secret')
        cmd._fetch_mtls_certificates.assert_called_once_with(username='admin', password='secret')
