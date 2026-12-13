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
    @patch('migasfree_client.cli.usercheck.is_windows', return_value=False)
    @patch('os.getgrouplist', return_value=[1000, 27], create=True)
    @patch('grp.getgrnam')
    @patch('pwd.getpwnam')
    @patch('grp.getgrgid')
    @patch('grp.getgrall', return_value=[])
    @patch.object(MigasFreeUserCheck, '_pam_auth', return_value=True)
    def test_run_auth_pam_admin_quiet(
        self, mock_pam, mock_grall, mock_grgid, mock_pwnam, mock_grnam, mock_grouplist, mock_win, mock_lin, mock_exit
    ):
        """Test user-check success via PAM + sudo group membership in quiet mode"""
        args = MagicMock(user='tux', password='secret', quiet=True, debug=False)

        mock_pw = MagicMock(pw_uid=1000, pw_gid=1000)
        mock_pwnam.return_value = mock_pw
        mock_grgid.return_value = MagicMock(gr_name='tux')
        mock_grnam.side_effect = (
            lambda name: MagicMock(gr_gid=27) if name == 'sudo' else (_ for _ in ()).throw(KeyError)
        )

        self.cmd.run(args)

        mock_pam.assert_called_once_with('tux', 'secret')
        res_json = json.loads(self.cmd.console.print.call_args[0][0])
        self.assertTrue(res_json['authenticated'])
        self.assertTrue(res_json['is_privileged'])
        self.assertEqual(res_json['username'], 'tux')
        self.assertEqual(res_json['platform'], 'linux')
        self.assertEqual(res_json['groups'], ['tux'])
        mock_exit.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=True)
    @patch('migasfree_client.cli.usercheck.is_windows', return_value=False)
    @patch('os.getgrouplist', return_value=[1000, 27], create=True)
    @patch('grp.getgrnam')
    @patch('pwd.getpwnam')
    @patch('grp.getgrgid')
    @patch('grp.getgrall', return_value=[])
    @patch.object(MigasFreeUserCheck, '_pam_auth', return_value=True)
    def test_run_auth_pam_admin_interactive(
        self, mock_pam, mock_grall, mock_grgid, mock_pwnam, mock_grnam, mock_grouplist, mock_win, mock_lin, mock_exit
    ):
        """Test user-check success via PAM in interactive mode (verbose)"""
        args = MagicMock(user='tux', password='secret', quiet=False, debug=False)

        mock_pwnam.return_value = MagicMock(pw_uid=1000, pw_gid=1000)
        mock_grgid.return_value = MagicMock(gr_name='tux')
        mock_grnam.side_effect = (
            lambda name: MagicMock(gr_gid=27) if name == 'sudo' else (_ for _ in ()).throw(KeyError)
        )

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
    @patch('os.geteuid', return_value=0, create=True)
    @patch('os.getuid', return_value=0, create=True)
    @patch('pwd.getpwnam', side_effect=KeyError('not found'))
    @patch('ctypes.util.find_library', side_effect=['libpam.so.0', 'libc.so.6'])
    @patch('ctypes.CDLL')
    def test_run_linux_pam_authenticates_and_checks_acct_mgmt(
        self, mock_cdll, mock_find_lib, mock_pwnam, mock_uid, mock_euid, mock_win, mock_lin, mock_exit
    ):
        """Test Linux PAM loads libpam/libc, calls pam_authenticate + pam_acct_mgmt, and closes session"""
        mock_libpam = MagicMock()
        mock_libpam.pam_start.return_value = 0
        mock_libpam.pam_authenticate.return_value = 0
        mock_libpam.pam_acct_mgmt.return_value = 0
        mock_libc = MagicMock()
        mock_cdll.side_effect = [mock_libpam, mock_libc]

        args = MagicMock(user='bob', password='pw', quiet=True, debug=False)
        with patch('os.path.isfile', return_value=False):
            self.cmd.run(args)

        mock_libpam.pam_start.assert_called_once()
        mock_libpam.pam_authenticate.assert_called_once()
        mock_libpam.pam_acct_mgmt.assert_called_once()
        mock_libpam.pam_end.assert_called_once()
        res_json = json.loads(self.cmd.console.print.call_args[0][0])
        self.assertTrue(res_json['authenticated'])
        self.assertFalse(res_json['is_privileged'])

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=True)
    @patch('migasfree_client.cli.usercheck.is_windows', return_value=False)
    @patch('os.geteuid', return_value=0, create=True)
    @patch('os.getuid', return_value=0, create=True)
    @patch('subprocess.run')
    @patch('pwd.getpwnam')
    @patch('grp.getgrgid')
    @patch('grp.getgrall', return_value=[])
    @patch.object(MigasFreeUserCheck, '_pam_auth', return_value=False)
    def test_root_caller_rejects_wrong_root_password(
        self,
        mock_pam,
        mock_grall,
        mock_grgid,
        mock_pwnam,
        mock_sub_run,
        mock_uid,
        mock_euid,
        mock_win,
        mock_lin,
        mock_exit,
    ):
        """Regression V4 2.4(1): running as root with wrong root password must NOT bypass auth via sudo -v"""
        mock_pwnam.return_value = MagicMock(pw_uid=0, pw_gid=0)
        mock_grgid.return_value = MagicMock(gr_name='root')

        args = MagicMock(user='root', password='wrong', quiet=True, debug=False)
        self.cmd.run(args)

        mock_sub_run.assert_not_called()
        res_json = json.loads(self.cmd.console.print.call_args[0][0])
        self.assertFalse(res_json['authenticated'])
        self.assertFalse(res_json['is_privileged'])

    @patch('os.geteuid', return_value=1000, create=True)
    @patch('os.getuid', return_value=1000, create=True)
    @patch('pwd.getpwuid')
    @patch('subprocess.run')
    @patch.object(MigasFreeUserCheck, '_pam_auth', return_value=False)
    def test_non_root_caller_uses_su_for_other_user_not_sudo(
        self, mock_pam, mock_sub_run, mock_pwuid, mock_uid, mock_euid
    ):
        """Regression V4 2.4(2): non-root user checking root must verify root via `su -- root`, not caller via `sudo -v`"""
        mock_pwuid.return_value = MagicMock(pw_name='alice')
        mock_sub_run.return_value = MagicMock(returncode=1)

        self.assertFalse(MigasFreeUserCheck._authenticate_linux('root', 'alice_password'))
        cmd_called = mock_sub_run.call_args[0][0]
        self.assertEqual(cmd_called, ['su', '-c', 'true', '--', 'root'])

    @patch('ctypes.util.find_library', side_effect=['libpam.so.0', 'libc.so.6'])
    @patch('ctypes.CDLL')
    def test_pam_acct_mgmt_rejects_locked_account(self, mock_cdll, mock_find_lib):
        """Regression V4 2.4(3): locked/expired account failing pam_acct_mgmt must return False"""
        mock_libpam = MagicMock()
        mock_libpam.pam_start.return_value = 0
        mock_libpam.pam_authenticate.return_value = 0
        mock_libpam.pam_acct_mgmt.return_value = 13  # PAM_ACCT_EXPIRED
        mock_cdll.side_effect = [mock_libpam, MagicMock()]

        self.assertFalse(MigasFreeUserCheck._pam_auth('lockeduser', 'validpass'))
        mock_libpam.pam_end.assert_called_once_with(unittest.mock.ANY, 13)

    @patch('os.geteuid', return_value=0, create=True)
    @patch('os.path.isfile', return_value=True)
    @patch('pwd.getpwnam', side_effect=KeyError)
    @patch('grp.getgrnam', side_effect=KeyError)
    @patch('subprocess.run')
    def test_sudoers_nopasswd_single_command_does_not_grant_full_admin(
        self, mock_sub_run, mock_grnam, mock_pwnam, mock_isfile, mock_euid
    ):
        """Regression V4 2.4(3): NOPASSWD on a single command must not mark user as full admin, while (ALL) ALL does"""
        mock_sub_run.return_value = MagicMock(
            returncode=0,
            stdout=b'User operator may run the following commands:\n    (ALL) NOPASSWD: /usr/bin/migasfree sync\n',
        )
        self.assertFalse(MigasFreeUserCheck._is_linux_privileged('operator'))

        mock_sub_run.return_value = MagicMock(
            returncode=0,
            stdout=b'User domainadmin may run the following commands:\n    (ALL : ALL) ALL\n',
        )
        self.assertTrue(MigasFreeUserCheck._is_linux_privileged('domainadmin'))

    @patch('subprocess.run')
    def test_invalid_hyphen_username_rejected(self, mock_sub_run):
        """Regression V4 2.4(4): usernames starting with '-' or empty passwords must be rejected immediately"""
        self.assertFalse(MigasFreeUserCheck._authenticate_linux('-oProxyCommand', 'secret'))
        self.assertFalse(MigasFreeUserCheck._authenticate_linux('root', ''))
        mock_sub_run.assert_not_called()

    @patch('sys.exit')
    @patch('migasfree_client.cli.usercheck.is_linux', return_value=True)
    @patch('migasfree_client.cli.usercheck.is_windows', return_value=False)
    @patch('pwd.getpwnam')
    @patch('grp.getgrgid')
    @patch('grp.getgrall', return_value=[])
    @patch.object(MigasFreeUserCheck, '_authenticate_linux', return_value=True)
    @patch.object(MigasFreeUserCheck, '_is_linux_privileged', return_value=True)
    def test_run_password_stdin_reads_from_stdin(
        self,
        mock_priv,
        mock_auth,
        mock_grall,
        mock_grgid,
        mock_pwnam,
        mock_win,
        mock_lin,
        mock_exit,
    ):
        """Test user-check --password-stdin reads password from stdin instead of argv"""
        import io

        mock_pwnam.return_value = MagicMock(pw_uid=1000, pw_gid=1000)
        mock_grgid.return_value = MagicMock(gr_name='sudo')

        args = MagicMock(user='alice', password=None, password_stdin=True, quiet=True, debug=False)
        with patch('sys.stdin', io.StringIO('secret-from-stdin\n')):
            self.cmd.run(args)

        mock_auth.assert_called_once_with('alice', 'secret-from-stdin')
        res_json = json.loads(self.cmd.console.print.call_args[0][0])
        self.assertTrue(res_json['authenticated'])
        self.assertTrue(res_json['is_privileged'])


if __name__ == '__main__':
    unittest.main()
