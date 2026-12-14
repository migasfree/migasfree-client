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
Unit tests for ConsoleRenderer service.
"""

import io
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.services.renderer import ConsoleRenderer
from migasfree_client.utils import is_windows


class TestConsoleRenderer(unittest.TestCase):
    """Test suite for ConsoleRenderer."""

    def setUp(self):
        self.mock_console = MagicMock()
        self.mock_error_console = MagicMock()
        self.renderer = ConsoleRenderer(
            console=self.mock_console,
            error_console=self.mock_error_console,
            error_file=None,
            json_mode=False,
        )

    def test_show_message_normal_mode(self):
        self.renderer.show_message('Testing message')
        self.mock_console.print.assert_called()

    @patch('sys.stdout', new_callable=io.StringIO)
    def test_show_message_json_mode(self, mock_stdout):
        json_renderer = ConsoleRenderer(json_mode=True)
        json_renderer.show_message('Processing', stage='hardware')

        output = mock_stdout.getvalue().strip()
        data = json.loads(output)
        self.assertEqual(data['type'], 'progress')
        self.assertEqual(data['stage'], 'hardware')
        self.assertEqual(data['percent'], 90)
        self.assertEqual(data['message'], 'Processing')

    def test_operation_ok_normal_mode(self):
        self.renderer.operation_ok('All good')
        self.mock_console.print.assert_called_once()
        self.assertIn('OK', self.mock_console.print.call_args[0][0])

    @patch('sys.stdout', new_callable=io.StringIO)
    def test_operation_ok_json_mode(self, mock_stdout):
        json_renderer = ConsoleRenderer(json_mode=True)
        json_renderer.operation_ok('Success')

        output = mock_stdout.getvalue().strip()
        data = json.loads(output)
        self.assertEqual(data['type'], 'status')
        self.assertEqual(data['stage'], 'ok')
        self.assertEqual(data['message'], 'Success')

    def test_operation_failed_normal_mode(self):
        self.renderer.operation_failed('Something went wrong')
        target_console = self.mock_console if is_windows() else self.mock_error_console
        target_console.print.assert_called_once()
        self.assertIn('ERROR', target_console.print.call_args[0][0])

    @patch('sys.stdout', new_callable=io.StringIO)
    def test_operation_failed_json_mode(self, mock_stdout):
        json_renderer = ConsoleRenderer(json_mode=True)
        json_renderer.operation_failed('Fatal error')

        output = mock_stdout.getvalue().strip()
        data = json.loads(output)
        self.assertEqual(data['type'], 'status')
        self.assertEqual(data['stage'], 'failed')
        self.assertEqual(data['message'], 'Fatal error')

    def test_write_and_report_error(self):
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            err_file = tmp.name

        try:
            renderer = ConsoleRenderer(
                console=self.mock_console,
                error_console=self.mock_error_console,
                error_file=err_file,
            )
            renderer.report_error('Test error logged')
            target_console = self.mock_console if is_windows() else self.mock_error_console
            target_console.print.assert_called_once()

            with open(err_file, encoding='utf-8') as f:
                content = f.read()
            self.assertIn('Test error logged', content)
        finally:
            if os.path.exists(err_file):
                os.remove(err_file)

    def test_show_config_options(self):
        options = [
            ('Server', 'https://test', 'MIGASFREE_CLIENT_SERVER', 'server', True, {}),
        ]
        self.renderer.show_config_options(options, config_file='/etc/migasfree.conf')
        self.mock_console.print.assert_called()

    def test_show_config_options_json_mode(self):
        json_renderer = ConsoleRenderer(console=self.mock_console, json_mode=True)
        options = [
            ('Server', 'https://test', 'MIGASFREE_CLIENT_SERVER', 'server', True, {}),
        ]
        json_renderer.show_config_options(options, config_file='/etc/migasfree.conf')
        self.mock_console.print.assert_not_called()

    def test_show_running_options(self):
        self.renderer.show_running_options(
            server_version='5.0',
            ssl_cert='/etc/cert.pem',
            pms='APT',
            architecture='x86_64',
        )
        self.mock_console.print.assert_called()

    def test_show_running_options_json_mode(self):
        json_renderer = ConsoleRenderer(console=self.mock_console, json_mode=True)
        json_renderer.show_running_options(
            server_version='5.0',
            ssl_cert='/etc/cert.pem',
            pms='APT',
            architecture='x86_64',
        )
        self.mock_console.print.assert_not_called()

    def test_default_error_console_does_not_force_terminal(self):
        renderer = ConsoleRenderer()
        self.assertIsNone(renderer.error_console._force_terminal)


if __name__ == '__main__':
    unittest.main()
