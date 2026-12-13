"""
Unit tests for migasfree_client.__main__
"""

import contextlib
import os
import sys
import tempfile
from unittest.mock import patch

from migasfree_client.__main__ import main, parse_args
from migasfree_client.utils import ALL_OK


class TestParseArgs:
    """Tests for CLI argument parsing"""

    def test_global_flags(self):
        """Test global --debug and --quiet flags"""
        args = parse_args(['--debug', '--quiet', 'version'])
        assert args.debug is True
        assert args.quiet is True
        assert args.cmd == 'version'

    def test_register_command(self):
        """Test parsing of register command and its arguments"""
        args = parse_args(['register', '-u', 'testuser', '-p', 'testpass', '-y'])
        assert args.cmd == 'register'
        assert args.user == 'testuser'
        assert args.password == 'testpass'
        assert args.assume_yes is True

    def test_sync_command(self):
        """Test parsing of sync command and its arguments"""
        args = parse_args(['sync', '-f', '-dev'])
        assert args.cmd == 'sync'
        assert args.force_upgrade is True
        assert args.devices is True

    def test_apps_command(self):
        """Test parsing of apps command"""
        args = parse_args(['apps', '-c', '123', '-j'])
        assert args.cmd == 'apps'
        assert args.category == '123'
        assert args.json is True

    def test_info_command(self):
        """Test parsing of info command"""
        args = parse_args(['info', 'id', '-j'])
        assert args.cmd == 'info'
        assert args.key == 'id'
        assert args.json is True


class TestMainRouting:
    """Tests for main() command dispatching"""

    @patch('migasfree_client.cli.sync.MigasFreeSync.run')
    def test_route_sync(self, mock_run):
        """Test routing to MigasFreeSync"""
        result = main(['sync'])
        assert result == ALL_OK
        mock_run.assert_called_once()
        args = mock_run.call_args[0][0]
        assert args.cmd == 'sync'

    @patch('migasfree_client.cli.register.MigasFreeRegister.run')
    def test_route_register(self, mock_run):
        """Test routing to MigasFreeRegister"""
        result = main(['register', '-u', 'u', '-p', 'p'])
        assert result == ALL_OK
        mock_run.assert_called_once()
        args = mock_run.call_args[0][0]
        assert args.cmd == 'register'

    @patch('migasfree_client.cli.apps.MigasFreeApps.run')
    def test_route_apps(self, mock_run):
        """Test routing to MigasFreeApps"""
        result = main(['apps'])
        assert result == ALL_OK
        mock_run.assert_called_once()

    @patch('migasfree_client.cli.info.MigasFreeInfo.run')
    def test_route_info(self, mock_run):
        """Test routing to MigasFreeInfo"""
        result = main(['info', 'id'])
        assert result == ALL_OK
        mock_run.assert_called_once()

    @patch('migasfree_client.cli.version.MigasFreeVersion.run')
    def test_route_version(self, mock_run):
        """Test routing to MigasFreeVersion"""
        result = main(['version'])
        assert result == ALL_OK
        mock_run.assert_called_once()

    @patch('migasfree_client.cli.mtls.MigasFreeImportMtls.run')
    def test_route_import_mtls(self, mock_run):
        """Test routing to MigasFreeImportMtls"""
        result = main(['import-mtls', '/path/to/cert.tar'])
        assert result == ALL_OK
        mock_run.assert_called_once()

    @patch('migasfree_client.cli.mtls.MigasFreeImportMtls.run')
    def test_route_import_mtls_with_server(self, mock_run):
        """Test routing to MigasFreeImportMtls with server flag"""
        result = main(['import-mtls', '/path/to/cert.tar', '--server', 'migasfree.example.com'])
        assert result == ALL_OK
        mock_run.assert_called_once()

    @patch('migasfree_client.cli.device.MigasFreeDevices.run')
    def test_route_devices(self, mock_run):
        """Test routing to MigasFreeDevices"""
        result = main(['devices'])
        assert result == ALL_OK
        mock_run.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.__main__.argparse.ArgumentParser.print_help')
    def test_main_no_args(self, mock_help, mock_exit):
        """Test main behavior when called without arguments"""
        # Patch sys.argv to simulate running with no arguments
        with patch.object(sys, 'argv', ['migasfree']):
            # parse_args should print help and exit
            parse_args([])
            mock_help.assert_called_once()
            mock_exit.assert_called_once_with(ALL_OK)

    def test_route_eval_with_exit(self):
        """Test routing to eval command and executing a script that uses exit"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write('exit(0)\n')
            temp_name = f.name

        try:
            try:
                main(['eval', temp_name])
                raise AssertionError('SystemExit should be raised')
            except SystemExit as e:
                assert e.code == 0
        finally:
            if os.path.exists(temp_name):
                os.remove(temp_name)

    def test_route_eval_with_quit(self):
        """Test routing to eval command and executing a script that uses quit"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write('quit(0)\n')
            temp_name = f.name

        try:
            try:
                main(['eval', temp_name])
                raise AssertionError('SystemExit should be raised')
            except SystemExit as e:
                assert e.code == 0
        finally:
            if os.path.exists(temp_name):
                os.remove(temp_name)

    @patch('migasfree_client.__main__.rprint')
    def test_route_eval_does_not_print_version(self, mock_rprint):
        """Test that eval subcommand does not print the program version"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write('exit(0)\n')
            temp_name = f.name

        try:
            with contextlib.suppress(SystemExit):
                main(['eval', temp_name])
            mock_rprint.assert_not_called()
        finally:
            if os.path.exists(temp_name):
                os.remove(temp_name)

    @patch('migasfree_client.cli.sync.MigasFreeSync.run')
    @patch('migasfree_client.__main__.rprint')
    def test_route_json_does_not_print_version(self, mock_rprint, mock_run):
        """Test that passing --json flag suppresses program version header to protect stdout."""
        main(['sync', '-j'])
        mock_rprint.assert_not_called()

    @patch('migasfree_client.cli.apps.MigasFreeApps.run')
    @patch('migasfree_client.__main__.rprint')
    def test_route_apps_json_does_not_print_version(self, mock_rprint, mock_run):
        """Test that passing --json on other commands also suppresses version header."""
        main(['apps', '--json'])
        mock_rprint.assert_not_called()

    @patch('migasfree_client.cli.sync.MigasFreeSync.run')
    @patch('migasfree_client.__main__.rprint')
    def test_route_quiet_does_not_print_version(self, mock_rprint, mock_run):
        """Test that passing -q/--quiet suppresses program version header."""
        main(['-q', 'sync'])
        mock_rprint.assert_not_called()

    @patch('migasfree_client.cli.sync.MigasFreeSync.run')
    @patch('migasfree_client.__main__.rprint')
    def test_route_normal_prints_version(self, mock_rprint, mock_run):
        """Test that normal invocation prints program version header."""
        main(['sync'])
        mock_rprint.assert_called_once()

    @patch('migasfree_client.cli.traits.MigasFreeTraits.run')
    @patch('migasfree_client.__main__.rprint')
    def test_route_traits_suppresses_version_header(self, mock_rprint, mock_run):
        """Test that traits invocation suppresses program version header for clean JSON."""
        main(['traits'])
        mock_rprint.assert_not_called()
        mock_run.assert_called_once()

    @patch('migasfree_client.cli.tags.MigasFreeTags.run')
    @patch('migasfree_client.__main__.rprint')
    def test_route_tags_get_suppresses_version_header(self, mock_rprint, mock_run):
        """Test that tags -g invocation suppresses program version header for clean JSON."""
        main(['tags', '-g'])
        mock_rprint.assert_not_called()
        mock_run.assert_called_once()

    def test_detect_default_lang_handles_python36_utf8_value_error(self):
        """Test _detect_default_lang falls back to C.UTF-8 when locale.getlocale() raises ValueError."""
        import migasfree_client

        with patch('migasfree_client.is_windows', return_value=False), patch(
            'migasfree_client.locale.getlocale', side_effect=ValueError('unknown locale: UTF-8')
        ):
            assert migasfree_client._detect_default_lang() == 'C.UTF-8'

    def test_setup_py_legacy_and_pep621_modes(self):
        """Test setup.py supplies install_requires on setuptools < 61 and defers to pyproject.toml on >= 61."""
        import runpy
        import types

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
        setup_path = os.path.join(repo_root, 'setup.py')

        captured = []
        fake_setuptools = types.ModuleType('setuptools')
        fake_setuptools.setup = lambda **kwargs: captured.append(kwargs)
        fake_cmd = types.ModuleType('setuptools.command')
        fake_build_py = types.ModuleType('setuptools.command.build_py')
        fake_build_py.build_py = object
        fake_install_data = types.ModuleType('setuptools.command.install_data')
        fake_install_data.install_data = object

        mock_modules = {
            'setuptools': fake_setuptools,
            'setuptools.command': fake_cmd,
            'setuptools.command.build_py': fake_build_py,
            'setuptools.command.install_data': fake_install_data,
        }

        with patch.dict('sys.modules', mock_modules):
            fake_setuptools.__version__ = '59.6.0'
            ns_legacy = runpy.run_path(setup_path)
            assert len(captured) == 1
            legacy_kwargs = captured[0]
            assert legacy_kwargs['python_requires'] == '>=3.6'
            assert "jwcrypto>=0.5.0,<1.4; python_version < '3.7'" in legacy_kwargs['install_requires']
            assert "rich>=9.5,<13; python_version < '3.7'" in legacy_kwargs['install_requires']
            assert 'migasfree = migasfree_client.__main__:main' in legacy_kwargs['entry_points']['console_scripts']

            pep621_kwargs = ns_legacy['_build_setup_kwargs']('78.1.1')
            assert list(pep621_kwargs.keys()) == ['cmdclass']

    def test_password_stdin_supported_on_user_check_register_and_upload(self):
        """Test --password-stdin flag is accepted on user-check, register, and upload and mutually exclusive with -p"""
        import pytest

        uc_args = parse_args(['user-check', '-u', 'alice', '--password-stdin'])
        assert uc_args.user == 'alice'
        assert uc_args.password is None
        assert uc_args.password_stdin is True

        reg_args = parse_args(['register', '-u', 'admin', '--password-stdin', '-y'])
        assert reg_args.password_stdin is True
        assert reg_args.assume_yes is True

        up_args = parse_args(['upload', '-u', 'pkg', '--password-stdin', '-f', 'a.deb'])
        assert up_args.password_stdin is True

        with pytest.raises(SystemExit):
            parse_args(['user-check', '-u', 'alice', '-p', 'secret', '--password-stdin'])
