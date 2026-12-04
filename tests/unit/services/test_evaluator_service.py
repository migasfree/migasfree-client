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
Unit tests for CodeEvaluatorService.
"""

import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.services.evaluator import CodeEvaluatorService


class TestCodeEvaluatorService(unittest.TestCase):
    """Test suite for CodeEvaluatorService."""

    def setUp(self):
        self.mock_console = MagicMock()
        self.service = CodeEvaluatorService(
            console=self.mock_console,
            is_windows_fn=lambda: False,
            is_linux_fn=lambda: True,
        )

    @patch('migasfree_client.utils.timeout_execute', return_value=(0, '42', ''))
    @patch('migasfree_client.utils.write_file')
    @patch('os.remove')
    def test_eval_code_python_success(self, mock_remove, mock_write, mock_exe):
        ret, out, err = self.service.eval_code('test_py', 'python', 'print(42)')
        self.assertEqual(ret, 0)
        self.assertEqual(out, '42')
        self.assertEqual(err, '')
        mock_exe.assert_called_once()
        cmd = mock_exe.call_args[0][0]
        self.assertEqual(cmd[0], 'python3')

    @patch('migasfree_client.utils.timeout_execute', return_value=(1, '', 'syntax error'))
    @patch('migasfree_client.utils.write_file')
    @patch('os.remove')
    def test_eval_code_error_callback(self, mock_remove, mock_write, mock_exe):
        on_error = MagicMock()
        ret, _out, err = self.service.eval_code('bad_code', 'python', 'def bad', on_error=on_error)
        self.assertEqual(ret, 1)
        self.assertEqual(err, 'syntax error')
        on_error.assert_called_once()
        self.assertIn('syntax error', on_error.call_args[0][0])

    def test_eval_code_unsupported_language(self):
        ret, out, err = self.service.eval_code('test_lua', 'lua', 'print("lua")')
        self.assertEqual(ret, 0)
        self.assertEqual(out, '')
        self.assertEqual(err, '')

    @patch('migasfree_client.utils.timeout_execute', return_value=(0, 'out_val', ''))
    @patch('migasfree_client.utils.write_file')
    @patch('os.remove')
    @patch('migasfree_client.network.get_network_info', return_value={'ip': '10.0.0.1'})
    @patch('migasfree_client.utils.get_user_info', return_value={'fullname': 'Admin User'})
    @patch('migasfree_client.utils.get_hardware_uuid', return_value='uuid-1234')
    @patch('socket.getfqdn', return_value='node.local')
    def test_eval_attributes(self, mock_fqdn, mock_uuid, mock_user, mock_net, mock_remove, mock_write, mock_exe):
        on_ok = MagicMock()
        on_stage = MagicMock()

        properties = [{'prefix': 'MODEL', 'language': 'bash', 'code': 'echo ThinkPad'}]
        res = self.service.eval_attributes(
            computer_id=123,
            computer_name='pc-1',
            graphic_user='admin',
            properties=properties,
            on_stage=on_stage,
            on_ok=on_ok,
        )

        self.assertEqual(res['id'], 123)
        self.assertEqual(res['name'], 'pc-1')
        self.assertEqual(res['ip_address'], '10.0.0.1')
        self.assertEqual(res['sync_fullname'], 'Admin User')
        self.assertEqual(res['sync_attributes']['MODEL'], 'out_val')
        on_ok.assert_called_once()
        on_stage.assert_called_once()

    @patch('migasfree_client.utils.timeout_execute', side_effect=[(0, 'disk full', ''), (0, '', '')])
    @patch('migasfree_client.utils.write_file')
    @patch('os.remove')
    def test_eval_faults(self, mock_remove, mock_write, mock_exe):
        on_ok = MagicMock()
        on_failed = MagicMock()

        faults = [
            {'name': 'DISK_FULL', 'language': 'bash', 'code': 'check_disk'},
            {'name': 'MEM_LEAK', 'language': 'bash', 'code': 'check_mem'},
        ]
        res = self.service.eval_faults(123, faults, on_ok=on_ok, on_failed=on_failed)

        self.assertEqual(res['id'], 123)
        self.assertIn('DISK_FULL', res['faults'])
        self.assertNotIn('MEM_LEAK', res['faults'])
        self.assertEqual(res['faults']['DISK_FULL'], 'disk full')
        on_failed.assert_called_once()
        on_ok.assert_called_once()


if __name__ == '__main__':
    unittest.main()
