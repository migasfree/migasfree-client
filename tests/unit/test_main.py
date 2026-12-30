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


class TestPackagingConsistency:
    """Tests for cross-file version sync, Py3.12+ RPM build helpers, and setup_msi options."""

    def test_version_synchronized_across_manifests(self):
        import json
        import re

        from migasfree_client import __version__

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
        with open(os.path.join(repo_root, 'packaging', 'wpt', 'pms', 'metadata.json'), encoding='utf-8') as f:
            wpt_meta = json.load(f)
        assert wpt_meta['version'] == __version__

        with open(os.path.join(repo_root, 'bin', 'PKGBUILD'), encoding='utf-8') as f:
            pkgbuild = f.read()
        match = re.search(r'^pkgver=(.+)$', pkgbuild, re.MULTILINE)
        assert match and match.group(1).strip() == __version__

    def test_rpm_install_script_and_spec_generator_avoid_distutils(self):
        import importlib.util

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
        with open(os.path.join(repo_root, 'scripts', 'rpm-install.sh'), encoding='utf-8') as f:
            rpm_install_sh = f.read()
        assert 'distutils' not in rpm_install_sh
        assert 'sysconfig' in rpm_install_sh

        build_rpm_path = os.path.join(repo_root, 'packaging', 'rpm', 'build_rpm.py')
        spec = importlib.util.spec_from_file_location('build_rpm', build_rpm_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        rpm_spec = mod.generate_spec(repo_root, 'fedora', 'migasfree_client-5.0.0.tar.gz')
        assert 'Version:        5.0.0' in rpm_spec
        assert 'Requires:       python3-rich' in rpm_spec
        assert '%setup -n migasfree_client-5.0.0' in rpm_spec
        assert '%define _unpackaged_files_terminate_build 0' in rpm_spec
        assert 'python3 setup.py install' in rpm_spec
        assert 'sh scripts/rpm-install.sh' not in rpm_spec
        assert '%changelog' in rpm_spec
        assert 'bdist_rpm' not in rpm_spec

    def test_setup_msi_includes_critical_runtime_packages_and_mo_helper(self):
        import runpy
        import types

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
        captured = []
        fake_cx = types.ModuleType('cx_Freeze')
        fake_cx.Executable = lambda *a, **kw: (a, kw)
        fake_cx.setup = lambda **kwargs: captured.append(kwargs)

        with patch.dict('sys.modules', {'cx_Freeze': fake_cx}):
            runpy.run_path(os.path.join(repo_root, 'setup_msi.py'))

        assert len(captured) == 1
        packages = captured[0]['options']['build_exe']['packages']
        for required_pkg in (
            'netifaces',
            'magic',
            'requests_toolbelt',
            'win32api',
            'win32net',
            'win32security',
            'win32ts',
        ):
            assert required_pkg in packages

    def test_stdeb_cfg_sets_package_without_python3_prefix(self):
        import configparser

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
        for distro in ('debian', 'ubuntu'):
            cfg = configparser.ConfigParser()
            cfg.read(os.path.join(repo_root, 'stdeb.cfg.d', distro), encoding='utf-8')
            defaults = cfg.defaults()
            assert defaults['source'] == 'migasfree-client'
            assert defaults['package'] == 'migasfree-client'
            assert defaults['package3'] == 'migasfree-client'
            assert 'migasfree_client' not in cfg.sections()


def test_route_all_cli_subcommands():
    """Test main() routes every registered CLI subcommand to its handler."""
    import pytest

    subcommand_targets = [
        (['install', 'vim'], 'migasfree_client.cli.sync.MigasFreeSync.run'),
        (['purge', 'vim'], 'migasfree_client.cli.sync.MigasFreeSync.run'),
        (['register'], 'migasfree_client.cli.register.MigasFreeRegister.run'),
        (['search', 'vim'], 'migasfree_client.cli.search.MigasFreeSearch.run'),
        (['label'], 'migasfree_client.cli.label.MigasFreeLabel.run'),
        (['upload', '-f', 'pkg.deb'], 'migasfree_client.cli.upload.MigasFreeUpload.run'),
        (['info'], 'migasfree_client.cli.info.MigasFreeInfo.run'),
        (['attributes'], 'migasfree_client.cli.attributes.MigasFreeAttributes.run'),
        (['version'], 'migasfree_client.cli.version.MigasFreeVersion.run'),
        (['network'], 'migasfree_client.cli.network.MigasFreeNetwork.run'),
        (['session'], 'migasfree_client.cli.session.MigasFreeSession.run'),
        (['remove-keys'], 'migasfree_client.cli.keys.MigasFreeRemoveKeys.run'),
        (['import-mtls', 'cert.tar'], 'migasfree_client.cli.mtls.MigasFreeImportMtls.run'),
        (['conf'], 'migasfree_client.cli.conf.MigasFreeConf.run'),
        (['packages', '-a'], 'migasfree_client.cli.packages.MigasFreePackages.run'),
        (['user-check', '-u', 'alice', '-p', 'pw'], 'migasfree_client.cli.usercheck.MigasFreeUserCheck.run'),
        (['categories'], 'migasfree_client.cli.apps.MigasFreeCategories.run'),
        (['devices'], 'migasfree_client.cli.device.MigasFreeDevices.run'),
    ]

    for argv, target in subcommand_targets:
        with patch(target) as mock_run, patch('migasfree_client.__main__.rprint'):
            assert main(argv) == ALL_OK
            mock_run.assert_called_once()

    with pytest.raises(SystemExit):
        parse_args(['unknown-subcommand'])
