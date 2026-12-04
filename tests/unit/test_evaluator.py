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
Tests for CodeEvaluatorMixin.
"""

import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.mixins.evaluator import CodeEvaluatorMixin


class ConcreteEvaluator(CodeEvaluatorMixin):
    """Concrete class to test the mixin"""

    def __init__(self):
        self._computer_id = 123
        self.migas_computer_name = 'test-comp'
        self._graphic_user = 'test-user'
        self.console = MagicMock()
        self.operation_ok = MagicMock()
        self.operation_failed = MagicMock()
        self._write_error = MagicMock()
        self._show_message = MagicMock()


class TestCodeEvaluatorMixin(unittest.TestCase):
    """Tests for CodeEvaluatorMixin"""

    def setUp(self):
        self.evaluator = ConcreteEvaluator()

    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.timeout_execute')
    @patch('migasfree_client.utils.is_windows', return_value=False)
    @patch('migasfree_client.utils.is_linux', return_value=True)
    def test_eval_code_python_linux(self, mock_linux, mock_windows, mock_execute, mock_write):
        """Test evaluating Python code on Linux"""
        mock_execute.return_value = (0, 'execution output', '')

        ret, output, _error = self.evaluator._eval_code('test-trait', 'python', 'print("hello")')

        self.assertEqual(ret, 0)
        self.assertEqual(output, 'execution output')
        mock_execute.assert_called()
        cmd = mock_execute.call_args[0][0]
        self.assertEqual(cmd[0], 'python3')

    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.timeout_execute')
    @patch('migasfree_client.utils.is_windows', return_value=True)
    @patch('migasfree_client.utils.is_linux', return_value=False)
    def test_eval_code_python_windows(self, mock_linux, mock_windows, mock_execute, mock_write):
        """Test evaluating Python code on Windows"""
        import sys

        mock_execute.return_value = (0, 'execution output', '')

        ret, output, _error = self.evaluator._eval_code('test-trait', 'python', 'print("hello")')

        self.assertEqual(ret, 0)
        self.assertEqual(output, 'execution output')
        mock_execute.assert_called()
        cmd = mock_execute.call_args[0][0]
        self.assertEqual(cmd[0], sys.executable)

    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.timeout_execute')
    @patch('migasfree_client.utils.is_windows', return_value=True)
    @patch('migasfree_client.utils.is_linux', return_value=False)
    @patch('sys.frozen', create=True)
    def test_eval_code_python_windows_frozen(self, mock_frozen, mock_linux, mock_windows, mock_execute, mock_write):
        """Test evaluating Python code on Windows in a frozen application"""
        import sys

        mock_execute.return_value = (0, 'execution output', '')

        ret, output, _error = self.evaluator._eval_code('test-trait', 'python', 'print("hello")')

        self.assertEqual(ret, 0)
        self.assertEqual(output, 'execution output')
        mock_execute.assert_called()
        cmd = mock_execute.call_args[0][0]
        self.assertEqual(cmd[0], sys.executable)
        self.assertEqual(cmd[1], 'eval')

    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.timeout_execute')
    @patch('migasfree_client.utils.is_windows', return_value=True)
    @patch('migasfree_client.utils.is_linux', return_value=False)
    def test_eval_code_cmd_windows(self, mock_linux, mock_windows, mock_execute, mock_write):
        """Test evaluating CMD script on Windows"""
        mock_execute.return_value = (0, 'execution output', '')

        ret, output, _error = self.evaluator._eval_code('test-trait', 'cmd', 'echo hello')

        self.assertEqual(ret, 0)
        self.assertEqual(output, 'execution output')
        mock_execute.assert_called()
        cmd = mock_execute.call_args[0][0]
        self.assertEqual(cmd[0], 'cmd')
        self.assertEqual(cmd[1], '/c')

    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.timeout_execute')
    @patch('migasfree_client.utils.is_windows', return_value=True)
    @patch('migasfree_client.utils.is_linux', return_value=False)
    def test_eval_code_powershell_windows(self, mock_linux, mock_windows, mock_execute, mock_write):
        """Test evaluating PowerShell script on Windows"""
        mock_execute.return_value = (0, 'execution output', '')

        ret, output, _error = self.evaluator._eval_code('test-trait', 'powershell', 'Write-Output hello')

        self.assertEqual(ret, 0)
        self.assertEqual(output, 'execution output')
        mock_execute.assert_called()
        cmd = mock_execute.call_args[0][0]
        self.assertEqual(cmd[0], 'powershell')
        self.assertEqual(cmd[4], 'Bypass')

    @patch('os.remove')
    @patch('os.close')
    @patch('tempfile.mkstemp', return_value=(99, '/tmp/test_code_eval'))
    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.timeout_execute', return_value=(0, 'output', ''))
    def test_eval_code_closes_fd_and_cleans_file(self, mock_exec, mock_write, mock_mkstemp, mock_close, mock_remove):
        """Test _eval_code closes file descriptor immediately and removes file on finish"""
        ret, _output, _error = self.evaluator._eval_code('test', 'python', 'print(1)')
        self.assertEqual(ret, 0)
        mock_close.assert_called_once_with(99)
        mock_remove.assert_called_once_with('/tmp/test_code_eval')

    @patch('os.remove')
    @patch('os.close')
    @patch('tempfile.mkstemp', return_value=(99, '/tmp/test_code_eval'))
    @patch('migasfree_client.utils.write_file')
    def test_eval_code_cleans_file_on_unsupported_language(self, mock_write, mock_mkstemp, mock_close, mock_remove):
        """Test _eval_code removes temp file even if language is not allowed"""
        ret, _output, _error = self.evaluator._eval_code('test', 'unsupported_lang', 'code')
        self.assertEqual(ret, 0)
        mock_close.assert_called_once_with(99)
        mock_remove.assert_called_once_with('/tmp/test_code_eval')

    @patch('os.remove')
    @patch('os.close')
    @patch('tempfile.mkstemp', return_value=(99, '/tmp/test_code_eval'))
    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.timeout_execute', side_effect=RuntimeError('Execution failed'))
    def test_eval_code_cleans_file_on_exception(self, mock_exec, mock_write, mock_mkstemp, mock_close, mock_remove):
        """Test _eval_code removes temp file even if timeout_execute raises exception"""
        with self.assertRaises(RuntimeError):
            self.evaluator._eval_code('test', 'python', 'print(1)')
        mock_close.assert_called_once_with(99)
        mock_remove.assert_called_once_with('/tmp/test_code_eval')

    @patch('socket.getfqdn', return_value='test.host')
    @patch('migasfree_client.network.get_network_info', return_value={'ip': '192.168.1.10'})
    @patch('migasfree_client.utils.get_user_info', return_value={'fullname': 'Test User'})
    @patch('migasfree_client.utils.get_hardware_uuid', return_value='UUID-123')
    def test_eval_attributes(self, mock_uuid, mock_user, mock_net, mock_fqdn):
        """Test evaluating multiple attributes (traits)"""
        with patch.object(ConcreteEvaluator, '_eval_code', return_value=(0, 'trait-value', '')):
            properties = [{'prefix': 'TRAIT1', 'language': 'python', 'code': '...'}]

            result = self.evaluator._eval_attributes(properties)

            self.assertEqual(result['sync_attributes']['TRAIT1'], 'trait-value')
            self.assertEqual(result['name'], 'test-comp')
            self.assertEqual(result['fqdn'], 'test.host')

    def test_eval_faults_with_output(self):
        """Test evaluating faults that return output (active faults)"""
        with patch.object(ConcreteEvaluator, '_eval_code', return_value=(0, 'System in error', '')):
            fault_definitions = [{'name': 'DISK_FULL', 'language': 'bash', 'code': '...'}]

            result = self.evaluator._eval_faults(fault_definitions)

            self.assertIn('DISK_FULL', result['faults'])
            self.assertEqual(result['faults']['DISK_FULL'], 'System in error')
            self.evaluator.operation_failed.assert_called()

    def test_eval_faults_no_output(self):
        """Test evaluating faults with no output (healthy state)"""
        with patch.object(ConcreteEvaluator, '_eval_code', return_value=(0, '', '')):
            fault_definitions = [{'name': 'DISK_FULL', 'language': 'bash', 'code': '...'}]

            result = self.evaluator._eval_faults(fault_definitions)

            self.assertEqual(result['faults'], {})
            self.evaluator.operation_ok.assert_called()


if __name__ == '__main__':
    unittest.main()
