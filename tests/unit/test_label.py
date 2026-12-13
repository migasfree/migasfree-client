import errno
import json
import unittest
from unittest.mock import MagicMock, patch

from rich.panel import Panel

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

    @patch.object(MigasFreeLabel, 'get_label')
    def test_show_label_calls_console_label(self, mock_get_label):
        """Test showing label renders directly to console panel"""
        mock_get_label.return_value = {
            'search': 'TEST-SEARCH',
            'uuid': 'TEST-UUID',
            'helpdesk': 'Contact Support',
            'name': 'test-name',
        }
        self.label._show_label()

        self.label.console.print.assert_called()
        # Find if Panel was printed
        printed_panels = [
            call[0][0] for call in self.label.console.print.call_args_list if call[0] and isinstance(call[0][0], Panel)
        ]
        self.assertEqual(len(printed_panels), 1)
        panel = printed_panels[0]
        self.assertIn('TEST-SEARCH', panel.renderable)
        self.assertIn('TEST-UUID', panel.renderable)
        self.assertIn('Contact Support', panel.renderable)

    def test_show_console_label(self):
        """Test console panel output content"""
        info = {
            'search': 'DEV-LABEL',
            'uuid': 'UUID-999',
            'helpdesk': 'helpdesk@example.com',
        }
        self.label._show_console_label(info)

        printed_panels = [
            call[0][0] for call in self.label.console.print.call_args_list if call[0] and isinstance(call[0][0], Panel)
        ]
        self.assertEqual(len(printed_panels), 1)
        self.assertIn('DEV-LABEL', printed_panels[0].renderable)
        self.assertIn('UUID-999', printed_panels[0].renderable)
        self.assertIn('helpdesk@example.com', printed_panels[0].renderable)

    def test_show_console_label_includes_port(self):
        """Test console panel renders port when migas_port is configured"""
        self.label.migas_protocol = 'https'
        self.label.migas_server = 'migasfree.example.com'
        self.label.migas_port = '8443'
        info = {'search': 'DEV-LABEL', 'uuid': 'UUID-999', 'helpdesk': 'support'}

        self.label._show_console_label(info)

        printed_panels = [
            call[0][0] for call in self.label.console.print.call_args_list if call[0] and isinstance(call[0][0], Panel)
        ]
        self.assertIn('https://migasfree.example.com:8443', printed_panels[0].renderable)

    @patch('sys.exit')
    @patch.object(MigasFreeLabel, '_show_label')
    def test_run(self, mock_show, mock_exit):
        """Test run method dispatcher"""
        args = MagicMock()
        args.cmd = 'label'
        args.json = False
        self.label.run(args)
        mock_show.assert_called_once()
        mock_exit.assert_called_once()

    @patch('sys.exit')
    @patch.object(MigasFreeLabel, 'get_label')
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
        printed_arg = self.label.console.print.call_args[0][0]
        parsed = json.loads(printed_arg)
        self.assertEqual(parsed['search'], 'TEST-SEARCH')
        self.assertEqual(parsed['uuid'], 'TEST-UUID')
        mock_exit.assert_called_once()

    def test_get_label_requires_sign_keys(self):
        """Test get_label exits with EPERM if sign keys check fails"""
        self.label._check_sign_keys = MagicMock(return_value=False)
        with self.assertRaises(SystemExit) as cm:
            self.label.get_label()
        self.assertEqual(cm.exception.code, errno.EPERM)


if __name__ == '__main__':
    unittest.main()
