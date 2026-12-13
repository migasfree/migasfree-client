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
import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from rich.table import Table

from migasfree_client.cli.attributes import MigasFreeAttributes
from migasfree_client.utils import ALL_OK


class TestMigasFreeAttributes(unittest.TestCase):
    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    def setUp(self, mock_log_config, mock_config, mock_root):
        with patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ):
            self.cmd = MigasFreeAttributes()
            self.cmd._computer_id = '123'
            self.cmd._api = MagicMock()
            self.cmd.console = MagicMock()
            self.cmd.error_console = MagicMock()
            self.cmd._check_sign_keys = MagicMock(return_value=True)
            self.cmd._get_keys_path = MagicMock(return_value='/tmp/keys')

    def test_get_assigned_attributes_returns_empty_without_private_key(self):
        with patch('os.path.isfile', return_value=False):
            self.assertEqual(self.cmd.get_assigned_attributes(), {})
        self.cmd.api.get_assigned_attributes.assert_not_called()

    @patch('os.path.isfile', return_value=True)
    def test_get_assigned_attributes_success(self, mock_isfile):
        expected = {'results': [{'id': 1, 'value': 'LAB'}]}
        self.cmd.api.get_assigned_attributes.return_value = expected
        result = self.cmd.get_assigned_attributes()
        self.assertEqual(result, expected)
        self.cmd.api.get_assigned_attributes.assert_called_once_with('123', exit_on_error=False)

    @patch('sys.exit', side_effect=SystemExit(errno.ENODATA))
    @patch('os.path.isfile', return_value=True)
    def test_get_assigned_attributes_api_error_exits(self, mock_isfile, mock_exit):
        self.cmd.api.get_assigned_attributes.return_value = {'error': {'info': 'Bad signature'}}
        self.cmd.operation_failed = MagicMock()
        with self.assertRaises(SystemExit):
            self.cmd.get_assigned_attributes()
        self.cmd.operation_failed.assert_called_once()
        mock_exit.assert_called_once_with(errno.ENODATA)

    def test_get_cid_attribute_returns_empty_without_private_key(self):
        with patch('os.path.isfile', return_value=False):
            self.assertEqual(self.cmd.get_cid_attribute(), {})
        self.cmd.api.get_cid_attribute.assert_not_called()

    @patch('os.path.isfile', return_value=True)
    def test_get_cid_attribute_success(self, mock_isfile):
        expected = {'results': [{'id': 9, 'value': 'CID-123'}]}
        self.cmd.api.get_cid_attribute.return_value = expected
        result = self.cmd.get_cid_attribute()
        self.assertEqual(result, expected)
        self.cmd.api.get_cid_attribute.assert_called_once_with('123', exit_on_error=False)

    @patch('sys.exit', side_effect=SystemExit(errno.ENODATA))
    @patch('os.path.isfile', return_value=True)
    def test_get_cid_attribute_api_error_exits(self, mock_isfile, mock_exit):
        self.cmd.api.get_cid_attribute.return_value = {'error': {'info': 'Not found'}}
        self.cmd.operation_failed = MagicMock()
        with self.assertRaises(SystemExit):
            self.cmd.get_cid_attribute()
        self.cmd.operation_failed.assert_called_once()
        mock_exit.assert_called_once_with(errno.ENODATA)

    def test_show_attributes_json_and_table_and_quiet(self):
        payload = {'results': [{'id': 10, 'value': 'IT'}, {'id': 20, 'value': 'LINUX'}]}

        with patch.object(self.cmd, 'get_assigned_attributes', return_value=payload):
            self.cmd._show_attributes(cid_only=False, output_json=True)
            self.cmd.console.print.assert_called_once_with(json.dumps(payload), soft_wrap=True, markup=False)

            self.cmd.console.reset_mock()
            self.cmd._quiet = False
            self.cmd._show_attributes(cid_only=False, output_json=False)
            self.assertIsInstance(self.cmd.console.print.call_args[0][0], Table)

            self.cmd.console.reset_mock()
            self.cmd._quiet = True
            self.cmd._show_attributes(cid_only=False, output_json=False)
            self.cmd.console.print.assert_any_call('10\tIT')
            self.cmd.console.print.assert_any_call('20\tLINUX')

    @patch('sys.exit', side_effect=SystemExit(ALL_OK))
    @patch('migasfree_client.cli.attributes.MigasFreeAttributes._init_command')
    def test_run_dispatches_cid_and_eot(self, mock_init, mock_exit):
        self.cmd._show_running_options = MagicMock()
        self.cmd.end_of_transmission = MagicMock()
        self.cmd.get_cid_attribute = MagicMock(return_value={'results': [{'id': 1, 'value': 'CID-1'}]})

        args = SimpleNamespace(cid=True, json=False, quiet=False, debug=False)
        with self.assertRaises(SystemExit):
            self.cmd.run(args)

        self.cmd._show_running_options.assert_called_once()
        self.cmd.get_cid_attribute.assert_called_once()
        self.cmd.end_of_transmission.assert_called_once()
        mock_exit.assert_called_once_with(ALL_OK)


if __name__ == '__main__':
    unittest.main()
