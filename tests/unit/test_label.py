import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.cli.label import MigasFreeLabel


class TestMigasFreeLabel(unittest.TestCase):
    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    def setUp(self, mock_log_config, mock_config, mock_root):
        with patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ):
            self.label = MigasFreeLabel()
            self.label._url_request = MagicMock()
            self.label._init_url_request = MagicMock()
            self.label._init_mtls = MagicMock()
            self.label._computer_id = '123'
            self.label._mtls_cert = 'cert-path'
            self.label.console = MagicMock()
            self.label._check_sign_keys = MagicMock(return_value=True)

    @patch('migasfree_client.cli.label.MigasFreeLabel._handle_response')
    def test_get_label(self, mock_handle):
        """Test getting label data from API"""
        mock_handle.return_value = {'id': '123'}
        with patch.object(self.label.api, 'get_label', return_value={'id': '123'}) as mock_api:
            result = self.label.get_label()
            mock_api.assert_called_with('123')
            self.assertEqual(result['id'], '123')

    @patch('migasfree_client.cli.label.is_xsession', return_value=True)
    @patch('migasfree_client.cli.label.MigasFreeLabel.get_label')
    @patch('migasfree_client.cli.label.write_file')
    @patch('migasfree_client.cli.label.execute_as_user')
    @patch('migasfree_client.cli.label.is_linux', return_value=True)
    @patch('migasfree_client.cli.label.is_windows', return_value=False)
    def test_show_label_linux(self, mock_windows, mock_linux, mock_execute, mock_write, mock_get_label, mock_xsession):
        """Test showing label on Linux (xdg-open)"""
        mock_get_label.return_value = {
            'search': 'TEST-SEARCH',
            'uuid': 'TEST-UUID',
            'helpdesk': 'Contact Support',
            'name': 'n',
        }
        self.label._show_label()
        mock_write.assert_called_once()
        mock_execute.assert_called_once()
        self.assertIn('xdg-open', mock_execute.call_args[0][0])

    @patch('migasfree_client.cli.label.is_xsession', return_value=False)
    @patch('migasfree_client.cli.label.MigasFreeLabel.get_label')
    @patch('migasfree_client.cli.label.write_file')
    @patch('migasfree_client.cli.label.execute_as_user')
    @patch('migasfree_client.cli.label.is_linux', return_value=True)
    @patch('migasfree_client.cli.label.is_windows', return_value=False)
    def test_show_label_linux_no_xsession(
        self, mock_windows, mock_linux, mock_execute, mock_write, mock_get_label, mock_xsession
    ):
        """Test showing label on Linux without X session (console fallback)"""
        mock_get_label.return_value = {
            'search': 'TEST-SEARCH',
            'uuid': 'TEST-UUID',
            'helpdesk': 'Contact Support',
            'name': 'n',
        }
        self.label._show_label()
        mock_write.assert_called_once()
        mock_execute.assert_not_called()
        self.label.console.print.assert_called()

    @patch('migasfree_client.cli.label.is_xsession', return_value=True)
    @patch('migasfree_client.cli.label.MigasFreeLabel.get_label')
    @patch('migasfree_client.cli.label.write_file')
    @patch('migasfree_client.cli.label.execute_as_user', side_effect=FileNotFoundError('xdg-open not found'))
    @patch('migasfree_client.cli.label.is_linux', return_value=True)
    @patch('migasfree_client.cli.label.is_windows', return_value=False)
    def test_show_label_linux_xdg_open_error(
        self, mock_windows, mock_linux, mock_execute, mock_write, mock_get_label, mock_xsession
    ):
        """Test showing label on Linux when xdg-open fails (console fallback)"""
        mock_get_label.return_value = {
            'search': 'TEST-SEARCH',
            'uuid': 'TEST-UUID',
            'helpdesk': 'Contact Support',
            'name': 'n',
        }
        self.label._show_label()
        mock_write.assert_called_once()
        mock_execute.assert_called_once()
        self.label.console.print.assert_called()

    @patch('migasfree_client.cli.label.MigasFreeLabel.get_label')
    @patch('migasfree_client.cli.label.write_file')
    @patch('migasfree_client.cli.label.execute_as_user', side_effect=FileNotFoundError('start not found'))
    @patch('migasfree_client.cli.label.is_linux', return_value=False)
    @patch('migasfree_client.cli.label.is_windows', return_value=True)
    def test_show_label_windows_error(self, mock_windows, mock_linux, mock_execute, mock_write, mock_get_label):
        """Test showing label on Windows when start command fails (console fallback)"""
        mock_get_label.return_value = {
            'search': 'TEST-SEARCH',
            'uuid': 'TEST-UUID',
            'helpdesk': 'Contact Support',
            'name': 'n',
        }
        self.label._show_label()
        mock_write.assert_called_once()
        mock_execute.assert_called_once()
        self.label.console.print.assert_called()

    @patch('sys.exit')
    @patch('migasfree_client.cli.label.MigasFreeLabel._show_label')
    def test_run(self, mock_show, mock_exit):
        """Test run method dispatcher"""
        args = MagicMock()
        args.cmd = 'label'
        args.json = False
        self.label.run(args)
        mock_show.assert_called_once()
        mock_exit.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.cli.label.MigasFreeLabel.get_label')
    def test_run_json(self, mock_get_label, mock_exit):
        """Test run method with json option"""
        mock_get_label.return_value = {
            'search': 'TEST-SEARCH',
            'uuid': 'TEST-UUID',
            'helpdesk': 'Contact Support',
        }
        args = MagicMock()
        args.cmd = 'label'
        args.json = True
        self.label.run(args)

        self.label.console.print.assert_called_once()
        # Verify JSON was printed
        printed_arg = self.label.console.print.call_args[0][0]
        import json

        parsed = json.loads(printed_arg)
        self.assertEqual(parsed['search'], 'TEST-SEARCH')
        self.assertEqual(parsed['uuid'], 'TEST-UUID')
        mock_exit.assert_called_once()


if __name__ == '__main__':
    unittest.main()
