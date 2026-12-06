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

import os
import sys
import unittest
from unittest.mock import patch

from migasfree_client import settings
from migasfree_client.services.evaluator import CodeEvaluatorService


class TestCodeEvaluatorService(unittest.TestCase):
    """Test suite for CodeEvaluatorService."""

    def setUp(self):
        self.service = CodeEvaluatorService(
            is_windows_fn=lambda: False,
            is_linux_fn=lambda: True,
        )

    @patch('migasfree_client.utils.timeout_execute', return_value=(0, '42', ''))
    @patch('migasfree_client.utils.write_file', return_value=True)
    @patch('os.remove')
    def test_eval_code_python_success(self, mock_remove, mock_write, mock_exe):
        ret, out, err = self.service.eval_code('test_py', 'python', 'print(42)')
        self.assertEqual(ret, 0)
        self.assertEqual(out, '42')
        self.assertEqual(err, '')
        mock_exe.assert_called_once()
        cmd = mock_exe.call_args[0][0]
        self.assertEqual(cmd[0], sys.executable)
        self.assertTrue(cmd[1].endswith('.py'))
        self.assertEqual(os.path.dirname(cmd[1]), settings.TMP_PATH)

    @patch('migasfree_client.utils.timeout_execute', return_value=(0, 'win-ok', ''))
    @patch('migasfree_client.utils.write_file', return_value=True)
    @patch('os.remove')
    def test_eval_code_windows_cmd_and_powershell_suffixes(self, mock_remove, mock_write, mock_exe):
        win_service = CodeEvaluatorService(
            is_windows_fn=lambda: True,
            is_linux_fn=lambda: False,
        )

        ret, out, _ = win_service.eval_code('test_cmd', 'cmd', '@echo off\necho win-ok')
        self.assertEqual(ret, 0)
        self.assertEqual(out, 'win-ok')
        cmd_args = mock_exe.call_args[0][0]
        self.assertEqual(cmd_args[:2], ['cmd', '/c'])
        self.assertTrue(cmd_args[2].endswith('.cmd'))
        self.assertEqual(mock_write.call_args[0][1], '@echo off\r\necho win-ok\r\n')

        mock_exe.reset_mock()
        ret, _, _ = win_service.eval_code('test_ps1', 'powershell', 'Write-Output "win-ok"')
        self.assertEqual(ret, 0)
        ps_args = mock_exe.call_args[0][0]
        self.assertEqual(
            ps_args[:-1],
            ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File'],
        )
        self.assertTrue(ps_args[-1].endswith('.ps1'))

    @patch('migasfree_client.utils.timeout_execute', return_value=(0, 'frozen-ok', ''))
    @patch('migasfree_client.utils.write_file', return_value=True)
    @patch('os.remove')
    def test_eval_code_python_frozen_uses_eval_subcommand(self, mock_remove, mock_write, mock_exe):
        with patch.object(sys, 'frozen', True, create=True):
            ret, out, _ = self.service.eval_code('test_frozen', 'python', 'print("frozen-ok")')

        self.assertEqual(ret, 0)
        self.assertEqual(out, 'frozen-ok')
        cmd_args = mock_exe.call_args[0][0]
        self.assertEqual(cmd_args[:2], [sys.executable, 'eval'])
        self.assertTrue(cmd_args[2].endswith('.py'))

    @patch('migasfree_client.utils.timeout_execute', return_value=(1, '', 'syntax error'))
    @patch('migasfree_client.utils.write_file', return_value=True)
    @patch('os.remove')
    def test_eval_code_error(self, mock_remove, mock_write, mock_exe):
        ret, out, err = self.service.eval_code('bad_code', 'python', 'def bad')
        self.assertEqual(ret, 1)
        self.assertEqual(out, '')
        self.assertEqual(err, 'syntax error')

    @patch('migasfree_client.utils.write_file')
    def test_eval_code_unsupported_language(self, mock_write):
        ret, out, err = self.service.eval_code('test_lua', 'lua', 'print("lua")')
        self.assertEqual(ret, 0)
        self.assertEqual(out, '')
        self.assertEqual(err, '')
        mock_write.assert_not_called()

    @patch('migasfree_client.utils.timeout_execute', return_value=(0, 'out_val', ''))
    @patch('migasfree_client.utils.write_file')
    @patch('os.remove')
    @patch('migasfree_client.network.get_network_info', return_value={'ip': '10.0.0.1'})
    @patch('migasfree_client.utils.get_user_info', return_value={'fullname': 'Admin User'})
    @patch('migasfree_client.utils.get_hardware_uuid', return_value='uuid-1234')
    @patch('socket.getfqdn', return_value='node.local')
    def test_eval_attributes(self, mock_fqdn, mock_uuid, mock_user, mock_net, mock_remove, mock_write, mock_exe):
        properties = [{'prefix': 'MODEL', 'language': 'bash', 'code': 'echo ThinkPad'}]
        payload, results = self.service.eval_attributes(
            computer_id=123,
            computer_name='pc-1',
            graphic_user='admin',
            properties=properties,
        )

        self.assertEqual(payload['id'], 123)
        self.assertEqual(payload['name'], 'pc-1')
        self.assertEqual(payload['ip_address'], '10.0.0.1')
        self.assertEqual(payload['sync_fullname'], 'Admin User')
        self.assertEqual(payload['sync_attributes']['MODEL'], 'out_val')
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['prefix'], 'MODEL')
        self.assertEqual(results[0]['ret'], 0)
        self.assertEqual(results[0]['output'], 'out_val')

    @patch('migasfree_client.utils.timeout_execute', side_effect=[(0, 'disk full', ''), (0, '', '')])
    @patch('migasfree_client.utils.write_file')
    @patch('os.remove')
    def test_eval_faults(self, mock_remove, mock_write, mock_exe):
        faults = [
            {'name': 'DISK_FULL', 'language': 'bash', 'code': 'check_disk'},
            {'name': 'MEM_LEAK', 'language': 'bash', 'code': 'check_mem'},
        ]
        payload, results = self.service.eval_faults(123, faults)

        self.assertEqual(payload['id'], 123)
        self.assertIn('DISK_FULL', payload['faults'])
        self.assertNotIn('MEM_LEAK', payload['faults'])
        self.assertEqual(payload['faults']['DISK_FULL'], 'disk full')
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['name'], 'DISK_FULL')
        self.assertEqual(results[0]['output'], 'disk full')
        self.assertEqual(results[1]['name'], 'MEM_LEAK')
        self.assertEqual(results[1]['output'], '')


if __name__ == '__main__':
    unittest.main()
