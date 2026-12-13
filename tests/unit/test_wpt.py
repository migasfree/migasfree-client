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

import unittest
from unittest.mock import patch

from migasfree_client.pms.wpt import Wpt


class TestWpt(unittest.TestCase):
    def setUp(self):
        self.wpt = Wpt()

    def test_init(self):
        self.assertEqual(self.wpt._name, 'wpt')
        self.assertEqual(self.wpt._pms, 'wpt')

    @patch('migasfree_client.pms.wpt.execute')
    def test_install(self, mock_execute):
        mock_execute.return_value = (0, '', '')
        self.assertTrue(self.wpt.install('package'))
        self.assertIn('install', mock_execute.call_args[0][0])
        self.assertIn('package', mock_execute.call_args[0][0])

    @patch('migasfree_client.pms.wpt.execute')
    def test_update_silent(self, mock_execute):
        mock_execute.return_value = (0, 'output', '')
        ret, _ = self.wpt.update_silent()
        self.assertTrue(ret)
        cmd = mock_execute.call_args[0][0]
        self.assertIn('upgrade', cmd)
        self.assertIn('--assume-yes', cmd)

    @patch('migasfree_client.pms.wpt.execute')
    def test_install_silent(self, mock_execute):
        with patch.object(self.wpt, '_get_installed_packages', return_value=set()):
            mock_execute.return_value = (0, 'output', '')
            ret, _ = self.wpt.install_silent(['package1'])
            self.assertTrue(ret)
            self.assertIn('install', mock_execute.call_args[0][0])
            self.assertIn('--assume-yes', mock_execute.call_args[0][0])
            self.assertIn('package1', mock_execute.call_args[0][0])

    @patch('migasfree_client.pms.wpt.execute')
    def test_remove_silent(self, mock_execute):
        with patch.object(self.wpt, '_get_installed_packages', return_value={'package1'}):
            mock_execute.return_value = (0, 'output', '')
            ret, _ = self.wpt.remove_silent(['package1'])
            self.assertTrue(ret)
            self.assertIn('remove', mock_execute.call_args[0][0])
            self.assertIn('--assume-yes', mock_execute.call_args[0][0])
            self.assertIn('package1', mock_execute.call_args[0][0])

    @patch('migasfree_client.pms.wpt.execute')
    def test_query_all_and_is_installed_end_to_end(self, mock_execute):
        # Real output format from 'wpt --quiet list --all --summary': name_version_arch
        wpt_list_output = """
vim_8.2.3456-1_x64
my_custom_app_1.0.0_x64
        """
        mock_execute.return_value = (0, wpt_list_output.strip(), '')
        result = self.wpt.query_all()
        self.assertEqual(result, ['my_custom_app_1.0.0_x64.tar.gz', 'vim_8.2.3456-1_x64.tar.gz'])
        self.assertTrue(self.wpt.is_installed('vim'))
        self.assertTrue(self.wpt.is_installed('my_custom_app'))
        self.assertFalse(self.wpt.is_installed('7zip'))

    def test_get_system_architecture(self):
        self.assertEqual(self.wpt.get_system_architecture(), 'x64')

    @patch('migasfree_client.pms.wpt.execute')
    def test_import_server_key(self, mock_execute):
        mock_execute.return_value = (0, 'Imported key successfully', '')
        self.assertTrue(self.wpt.import_server_key('/path/to/key'))
        self.assertIn('import-key', mock_execute.call_args[0][0])
        self.assertIn('/path/to/key', mock_execute.call_args[0][0])

    @patch('migasfree_client.pms.wpt.execute')
    def test_import_server_key_failure(self, mock_execute):
        mock_execute.return_value = (1, 'GPG not found', 'Failed to import GPG key')
        with patch('migasfree_client.pms.wpt.logger.error') as mock_log:
            self.assertFalse(self.wpt.import_server_key('/path/to/key'))
            mock_log.assert_called_with('Failed to import server key: %s', 'GPG not found Failed to import GPG key')

    @patch('migasfree_client.pms.wpt.execute')
    def test_install_and_remove_silent_use_real_installed_parser(self, mock_execute):
        wpt_out = 'my_custom_app_1.0.0_x64\nvim_9.0_x64\n'
        mock_execute.side_effect = [
            (0, wpt_out, ''),
            (0, 'ok', ''),
            (0, wpt_out, ''),
            (0, 'ok', ''),
        ]

        ret, _ = self.wpt.install_silent(['my_custom_app', '7zip'])
        self.assertTrue(ret)
        self.assertIn('7zip', mock_execute.call_args_list[1][0][0])
        self.assertNotIn('my_custom_app', mock_execute.call_args_list[1][0][0])

        ret, _ = self.wpt.remove_silent(['my_custom_app', 'absent'])
        self.assertTrue(ret)
        self.assertIn('my_custom_app', mock_execute.call_args_list[3][0][0])
        self.assertNotIn('absent', mock_execute.call_args_list[3][0][0])


if __name__ == '__main__':
    unittest.main()
