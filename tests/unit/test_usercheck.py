import json
import sys
import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.utils.system import is_windows

# Mock pwd and grp on Windows to avoid ModuleNotFoundError during patch decoration
if is_windows():
    sys.modules['pwd'] = MagicMock()
    sys.modules['grp'] = MagicMock()

from migasfree_client.cli.usercheck import MigasFreeUserCheck


class TestMigasFreeUserCheck(unittest.TestCase):
    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    def setUp(self, mock_log_config, mock_config, mock_root):
        with patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ):
            self.cmd = MigasFreeUserCheck()
            self.cmd.console = MagicMock()

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=True)
    @patch('getpass.getuser', return_value='tux')
    @patch('pwd.getpwnam')
    @patch('grp.getgrgid')
    @patch('grp.getgrall', return_value=[])
    @patch('subprocess.run')
    def test_run_auth_sudo_success_quiet(
        self, mock_sub_run, mock_grall, mock_grgid, mock_pwnam, mock_getuser, mock_sys, mock_exit
    ):
        """Test user-check success via sudo_auth in quiet mode"""
        args = MagicMock()
        args.user = 'tux'
        args.password = 'secret'
        args.quiet = True
        args.debug = False

        # Mock pwd info
        mock_pw = MagicMock()
        mock_pw.pw_gid = 1000
        mock_pwnam.return_value = mock_pw

        mock_gr = MagicMock()
        mock_gr.gr_name = 'tux'
        mock_grgid.return_value = mock_gr

        # Mock subprocess successful authentication (sudo -S)
        mock_res = MagicMock()
        mock_res.returncode = 0
        mock_sub_run.return_value = mock_res

        self.cmd.run(args)

        mock_sub_run.assert_called_once()
        # Verify JSON output structure
        args_called = self.cmd.console.print.call_args[0][0]
        res_json = json.loads(args_called)
        self.assertTrue(res_json['authenticated'])
        self.assertTrue(res_json['is_privileged'])
        self.assertEqual(res_json['username'], 'tux')
        self.assertEqual(res_json['platform'], 'linux')
        self.assertEqual(res_json['groups'], ['tux'])
        mock_exit.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=True)
    @patch('getpass.getuser', return_value='tux')
    @patch('pwd.getpwnam')
    @patch('grp.getgrgid')
    @patch('grp.getgrall', return_value=[])
    @patch('subprocess.run')
    def test_run_auth_sudo_success_interactive(
        self, mock_sub_run, mock_grall, mock_grgid, mock_pwnam, mock_getuser, mock_sys, mock_exit
    ):
        """Test user-check success via sudo_auth in interactive mode (verbose)"""
        args = MagicMock()
        args.user = 'tux'
        args.password = 'secret'
        args.quiet = False
        args.debug = False

        # Mock pwd info
        mock_pw = MagicMock()
        mock_pw.pw_gid = 1000
        mock_pwnam.return_value = mock_pw

        mock_gr = MagicMock()
        mock_gr.gr_name = 'tux'
        mock_grgid.return_value = mock_gr

        # Mock subprocess successful authentication (sudo -S)
        mock_res = MagicMock()
        mock_res.returncode = 0
        mock_sub_run.return_value = mock_res

        self.cmd.run(args)

        args_called = [
            call[1][0] for call in self.cmd.console.print.mock_calls if call[1] and isinstance(call[1][0], str)
        ]
        self.assertTrue(any('tux' in arg for arg in args_called))
        self.assertTrue(any('linux' in arg for arg in args_called))
        mock_exit.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=False)
    @patch('migasfree_client.cli.usercheck.is_windows', return_value=True)
    def test_run_windows_standard_user_not_privileged(self, mock_win, mock_lin, mock_exit):
        """Test Windows auth uses LOGON32_* constants, checks token membership, and closes handles"""
        mock_token = MagicMock()
        mock_imp_token = MagicMock()
        mock_win32security = MagicMock()
        mock_win32security.error = RuntimeError
        mock_win32security.LOGON32_LOGON_NETWORK = 3
        mock_win32security.LOGON32_PROVIDER_DEFAULT = 0
        mock_win32security.WinBuiltinAdministratorsSid = 26
        mock_win32security.SecurityImpersonation = 2
        mock_win32security.LogonUser.return_value = mock_token
        mock_win32security.DuplicateToken.return_value = mock_imp_token
        mock_win32security.CheckTokenMembership.return_value = False

        mock_win32net = MagicMock()
        mock_win32net.NetUserGetLocalGroups.return_value = ['Users']
        mock_win32net.NetUserGetGroups.return_value = [('None', 0)]

        args = MagicMock(user='alice', password='pw', quiet=True, debug=False)

        with patch.dict('sys.modules', {'win32security': mock_win32security, 'win32net': mock_win32net}):
            self.cmd.run(args)

        mock_win32security.LogonUser.assert_called_once_with('alice', unittest.mock.ANY, 'pw', 3, 0)
        mock_win32security.CheckTokenMembership.assert_called_once()
        mock_imp_token.Close.assert_called_once()
        mock_token.Close.assert_called_once()

        res_json = json.loads(self.cmd.console.print.call_args[0][0])
        self.assertTrue(res_json['authenticated'])
        self.assertFalse(res_json['is_privileged'])
        self.assertEqual(res_json['platform'], 'windows')
        self.assertEqual(res_json['groups'], ['Users', 'None'])

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=False)
    @patch('migasfree_client.cli.usercheck.is_windows', return_value=False)
    def test_run_other_platform_no_unbound_error(self, mock_win, mock_lin, mock_exit):
        """Test non-Linux/non-Windows platform does not raise UnboundLocalError"""
        args = MagicMock(user='bob', password='pw', quiet=True, debug=False)
        self.cmd.run(args)

        res_json = json.loads(self.cmd.console.print.call_args[0][0])
        self.assertFalse(res_json['authenticated'])
        self.assertFalse(res_json['is_privileged'])
        self.assertEqual(res_json['platform'], sys.platform.lower())

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=True)
    @patch('migasfree_client.cli.usercheck.is_windows', return_value=False)
    @patch('getpass.getuser', return_value='other')
    @patch('pwd.getpwnam', side_effect=KeyError('not found'))
    @patch('ctypes.util.find_library', side_effect=['libpam.so.0', 'libc.so.6'])
    @patch('ctypes.CDLL')
    def test_run_linux_pam_fallback(
        self, mock_cdll, mock_find_lib, mock_pwnam, mock_getuser, mock_win, mock_lin, mock_exit
    ):
        """Test Linux PAM fallback loads both libpam and libc and authenticates"""
        mock_libpam = MagicMock()
        mock_libpam.pam_start.return_value = 0
        mock_libpam.pam_authenticate.return_value = 0
        mock_libc = MagicMock()
        mock_cdll.side_effect = [mock_libpam, mock_libc]

        args = MagicMock(user='bob', password='pw', quiet=True, debug=False)
        self.cmd.run(args)

        mock_libpam.pam_start.assert_called_once()
        mock_libpam.pam_authenticate.assert_called_once()
        mock_libpam.pam_end.assert_called_once()
        res_json = json.loads(self.cmd.console.print.call_args[0][0])
        self.assertTrue(res_json['authenticated'])
        self.assertFalse(res_json['is_privileged'])


if __name__ == '__main__':
    unittest.main()
