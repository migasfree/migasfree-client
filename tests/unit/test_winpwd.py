import os
import sys
import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.utils.system import is_windows


# Define spoofed classes for Linux/Non-Windows test recording
class Win32NetError(Exception):
    pass


# Patch sys.modules early to avoid import errors on Linux
if not is_windows():
    win32net_mock = MagicMock()
    win32net_mock.error = Win32NetError
    sys.modules['win32api'] = MagicMock()
    sys.modules['win32net'] = win32net_mock
    sys.modules['win32security'] = MagicMock()

# Now we can safely import these. On Windows, they'll be the real ones.
# On Linux, they'll be our mocks from sys.modules.
import win32net  # noqa: E402

from migasfree_client.winpwd import getpwall, getpwnam, getpwuid, struct_passwd  # noqa: E402


class TestWinPwd(unittest.TestCase):
    def test_struct_passwd_iteration(self):
        passwd = struct_passwd('user', 'pass', 'uid', 'gid', 'gecos', 'dir', 'shell')
        items = list(passwd)
        self.assertEqual(items, ['user', 'pass', 'uid', 'gid', 'gecos', 'dir', 'shell'])
        self.assertEqual(passwd[0], 'user')
        self.assertEqual(passwd.pw_name, 'user')

    @patch('win32security.LookupAccountName')
    @patch('win32security.ConvertSidToStringSid')
    def test_get_user_sid(self, mock_convert, mock_lookup):
        mock_convert.return_value = 'S-1-5-21-XXX'
        mock_lookup.return_value = ('sid_obj', 'domain', 'type')

        from migasfree_client.winpwd import _get_user_sid

        result = _get_user_sid('testuser')
        self.assertEqual(result, 'S-1-5-21-XXX')

    @patch('win32security.ConvertStringSidToSid')
    @patch('win32security.LookupAccountSid')
    def test_get_username_from_sid(self, mock_lookup, mock_convert):
        mock_lookup.return_value = ('testuser', 'domain', 'type')
        mock_convert.return_value = 'sid_obj'

        from migasfree_client.winpwd import _get_username_from_sid

        result = _get_username_from_sid('S-1-5-21-XXX')
        self.assertEqual(result, 'testuser')

    def test_get_user_home(self):
        from migasfree_client.winpwd import _get_user_home

        with patch.dict(os.environ, {'USERNAME': 'testuser', 'USERPROFILE': 'C:\\Users\\testuser'}):
            self.assertEqual(_get_user_home('testuser'), 'C:\\Users\\testuser')

            if sys.platform != 'win32':
                # On non-windows, construction uses os.path.join which handles slashes differently
                # but we just want to ensure it works for current user
                pass
            else:
                self.assertEqual(_get_user_home('other'), 'C:\\Users\\other')

    @patch('migasfree_client.winpwd._get_user_sid', return_value='')
    def test_get_user_home_under_local_system(self, mock_sid):
        from migasfree_client.winpwd import _get_user_home

        with patch.dict(
            os.environ,
            {
                'USERNAME': 'SYSTEM',
                'USERPROFILE': 'C:\\Windows\\system32\\config\\systemprofile',
                'SYSTEMDRIVE': 'C:',
            },
        ):
            self.assertEqual(_get_user_home('alice'), os.path.join('C:\\Users', 'alice'))

    @patch('migasfree_client.winpwd.os.path.expandvars', return_value='D:\\Users\\alice')
    @patch('migasfree_client.winpwd._get_user_sid', return_value='S-1-5-21-123')
    def test_get_user_home_from_registry_profile_list(self, mock_sid, mock_expand):
        from migasfree_client.winpwd import _get_user_home

        mock_winreg = MagicMock()
        mock_winreg.HKEY_LOCAL_MACHINE = 1
        mock_winreg.QueryValueEx.return_value = ('%SYSTEMDRIVE%\\Users\\alice', 1)

        with patch.dict(sys.modules, {'winreg': mock_winreg}):
            result = _get_user_home('alice')
            self.assertEqual(result, 'D:\\Users\\alice')
            mock_expand.assert_called_once_with('%SYSTEMDRIVE%\\Users\\alice')

    @patch('migasfree_client.winpwd._get_username_from_sid', return_value='testuser')
    @patch('migasfree_client.winpwd.getpwnam')
    def test_getpwuid_sid_string(self, mock_getpwnam, mock_get_username):
        getpwuid('S-1-5-21-XXX')
        mock_getpwnam.assert_called_with('testuser')

    def test_getpwuid_int_raises_key_error(self):
        with self.assertRaises(KeyError):
            getpwuid(1000)

    def test_getpwuid_empty_raises_key_error(self):
        with self.assertRaises(KeyError):
            getpwuid('')

    @patch('win32net.NetUserGetInfo')
    @patch('migasfree_client.winpwd._get_user_sid', return_value='S-1-2-3')
    def test_getpwnam_success(self, mock_sid, mock_getinfo):
        mock_getinfo.return_value = {'name': 'testuser', 'full_name': 'Test User'}
        res = getpwnam('testuser')
        self.assertEqual(res.pw_name, 'testuser')
        self.assertEqual(res.pw_gecos, 'Test User')

    @patch('win32net.NetUserGetInfo')
    @patch('migasfree_client.winpwd._get_user_sid', return_value=None)
    def test_getpwnam_failure(self, mock_sid, mock_getinfo):
        mock_getinfo.side_effect = win32net.error('User not found')
        with self.assertRaises(KeyError):
            getpwnam('nonexistent')

    @patch('win32net.NetUserEnum')
    @patch('migasfree_client.winpwd.getpwnam')
    def test_getpwall(self, mock_getpwnam, mock_enum):
        mock_enum.return_value = ([{'name': 'u1'}, {'name': 'u2'}], 2, 0)
        mock_getpwnam.side_effect = lambda x: struct_passwd(x, 'x', 's', '', '', '', '')

        users = getpwall()
        self.assertEqual(len(users), 2)
        self.assertEqual(users[0].pw_name, 'u1')


if __name__ == '__main__':
    unittest.main()
