import json
import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.cli.packages import MigasFreePackages


class TestMigasFreePackages(unittest.TestCase):
    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    def setUp(self, mock_log_config, mock_config, mock_root):
        with patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ):
            self.cmd = MigasFreePackages()
            self.cmd.console = MagicMock()
            self.cmd.pms = MagicMock()

    @patch('sys.exit')
    def test_run_available_quiet(self, mock_exit):
        """Test packages --available with quiet/silent mode"""
        args = MagicMock()
        args.available = True
        args.installed = False
        args.check = False
        args.quiet = True
        args.debug = False

        self.cmd.pms.available_packages.return_value = ['google-chrome-stable', 'firefox-esr']

        self.cmd.run(args)

        self.cmd.pms.available_packages.assert_called_once()
        self.cmd.console.print.assert_called_once_with(
            json.dumps(['google-chrome-stable', 'firefox-esr']), soft_wrap=True, markup=False
        )
        mock_exit.assert_called_once()

    @patch('sys.exit')
    def test_run_available_interactive(self, mock_exit):
        """Test packages --available in interactive mode (verbose)"""
        args = MagicMock()
        args.available = True
        args.installed = False
        args.check = False
        args.quiet = False
        args.debug = False

        self.cmd.pms.available_packages.return_value = ['google-chrome-stable', 'firefox-esr']

        self.cmd.run(args)

        self.cmd.pms.available_packages.assert_called_once()
        self.cmd.console.print.assert_any_call('Total Available Packages: 2', style='bold')
        mock_exit.assert_called_once()

    @patch('sys.exit')
    def test_run_installed_quiet(self, mock_exit):
        """Test packages --installed with quiet/silent mode"""
        args = MagicMock()
        args.available = False
        args.installed = True
        args.check = False
        args.quiet = True
        args.debug = False

        self.cmd.pms.query_all.return_value = ['firefox-esr_115.8_amd64.deb']

        self.cmd.run(args)

        self.cmd.pms.query_all.assert_called_once()
        self.cmd.console.print.assert_called_once_with(
            json.dumps(['firefox-esr_115.8_amd64.deb']), soft_wrap=True, markup=False
        )
        mock_exit.assert_called_once()

    @patch('migasfree_client.cli.packages.Table')
    @patch('sys.exit')
    def test_run_installed_interactive_parses_compound_extensions_and_underscores(self, mock_exit, mock_table_cls):
        """Test packages --installed table uses self.pms.parse_package for x86_64 and compound extensions"""
        from migasfree_client.pms.pacman import Pacman

        mock_table = MagicMock()
        mock_table_cls.return_value = mock_table
        args = MagicMock(available=False, installed=True, check=False, quiet=False, debug=False)
        self.cmd.pms = Pacman()

        with patch.object(
            self.cmd.pms,
            'query_all',
            return_value=[
                'lm_sensors_1:3.6.0-2_x86_64.pkg.tar.zst',
                'wpa_supplicant_2:2.10-8_x86_64.pkg.tar.xz',
            ],
        ):
            self.cmd.run(args)

        mock_table.add_row.assert_any_call('lm_sensors', '1:3.6.0-2', 'x86_64')
        mock_table.add_row.assert_any_call('wpa_supplicant', '2:2.10-8', 'x86_64')
        mock_exit.assert_called_once()

    @patch('sys.exit')
    def test_run_check_quiet(self, mock_exit):
        """Test packages --check with quiet/silent mode"""
        args = MagicMock()
        args.available = False
        args.installed = False
        args.check = ['["firefox-esr", "non-existent"]']
        args.quiet = True
        args.debug = False

        self.cmd.pms.is_installed.side_effect = lambda pkg: pkg == 'firefox-esr'

        self.cmd.run(args)

        self.cmd.pms.is_installed.assert_any_call('firefox-esr')
        self.cmd.pms.is_installed.assert_any_call('non-existent')
        self.cmd.console.print.assert_called_once_with(json.dumps(['firefox-esr']), soft_wrap=True, markup=False)
        mock_exit.assert_called_once()

    @patch('sys.exit')
    def test_run_check_non_list_json(self, mock_exit):
        """Test packages --check rejects valid JSON that is not a list"""
        args = MagicMock()
        args.available = False
        args.installed = False
        args.check = ['{"pkg": "firefox-esr"}']
        args.quiet = True
        args.debug = False

        self.cmd.run(args)

        self.cmd.pms.is_installed.assert_not_called()
        printed = self.cmd.console.print.call_args[0][0]
        self.assertIn('error', json.loads(printed))
        self.assertTrue(mock_exit.called)


if __name__ == '__main__':
    unittest.main()
