"""
Tests for sync-related functionality.
"""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.cli.sync import MigasFreeSync
from migasfree_client.utils import is_windows


class TestMigasFreeSync(unittest.TestCase):
    """Tests for MigasFreeSync class"""

    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('signal.signal')
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    @patch('migasfree_client.utils.get_graphic_pid', return_value=(None, None))
    def setUp(self, mock_graphic, mock_log_config, mock_config, mock_signal, mock_root):
        # We need to mock settings.TMP_PATH and other paths to avoid local side effects
        test_tmp = tempfile.gettempdir()
        with patch('migasfree_client.settings.TMP_PATH', test_tmp), patch(
            'migasfree_client.settings.CONF_FILE', os.path.join(test_tmp, 'migasfree.conf')
        ), patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ):
            self.sync = MigasFreeSync()
            self.sync._check_sign_keys = MagicMock(return_value=True)
            self.sync.pms = MagicMock()
            self.sync._url_request = MagicMock()
            self.sync._computer_id = 123

    def test_software_history_no_file(self):
        """Test software_history when history file does not exist"""
        with patch('os.path.isfile', return_value=False):
            history = self.sync.software_history(['pkg1', 'pkg2'])
            self.assertEqual(history, {})

    @patch('migasfree_client.utils.compare_lists')
    def test_software_history_with_changes(self, mock_compare):
        """Test software_history correctly identifies changes"""
        mock_compare.return_value = ['+pkg3', '-pkg0']

        # We need to mock the file reading
        with patch('os.path.isfile', return_value=True), patch('os.stat') as mock_stat, patch(
            'builtins.open', unittest.mock.mock_open(read_data='pkg1\npkg2')
        ):
            mock_stat.return_value.st_size = 10

            history = self.sync.software_history(['pkg1', 'pkg2', 'pkg3'])

            self.assertEqual(history['installed'], ['+pkg3'])
            self.assertEqual(history['uninstalled'], ['-pkg0'])

    def test_get_repositories_success(self):
        """Test get_repositories successfully fetches repos"""
        expected_repos = [{'source_template': 'deb http://server/repo'}]
        # Mock get_repos_key to return True
        with patch.object(self.sync, 'get_repos_key', return_value=True), patch.object(
            self.sync.api, 'get_repositories', return_value=expected_repos
        ) as mock_get_repos:
            repos = self.sync.get_repositories()
            self.assertEqual(repos, expected_repos)
            mock_get_repos.assert_called_once_with(123, exit_on_error=False)

    def test_get_mandatory_packages(self):
        """Test get_mandatory_packages fetches correct data"""
        expected = {'install': ['pkg1'], 'remove': ['pkg2']}
        with patch.object(self.sync.api, 'get_mandatory_packages', return_value=expected) as mock_get_mandatory:
            result = self.sync.get_mandatory_packages()
            self.assertEqual(result, expected)
            mock_get_mandatory.assert_called_once_with(123, exit_on_error=False)

    def test_mandatory_pkgs_orchestration(self):
        """Test mandatory_pkgs calls install/uninstall correctly"""
        response = {'install': ['p1'], 'remove': ['p2']}
        with patch.object(self.sync, 'get_mandatory_packages', return_value=response), patch.object(
            self.sync, 'uninstall_packages'
        ) as mock_uninstall, patch.object(self.sync, 'install_mandatory_packages') as mock_install:
            self.sync.mandatory_pkgs()
            mock_uninstall.assert_called_with(['p2'])
            mock_install.assert_called_with(['p1'])

    def test_sync_logical_devices_no_devices(self):
        """Test sync_logical_devices returns False if no devices from API"""
        with patch.object(self.sync, 'get_devices', return_value=None):
            self.assertFalse(self.sync.sync_logical_devices())

    @patch('migasfree_client.utils.is_windows', return_value=False)
    def test_is_migasfree_printer(self, mock_win):
        """Test identification of Migasfree-formatted printer strings"""
        self.assertTrue(self.sync._is_migasfree_printer('HP__LJ__print__office__42'))
        self.assertFalse(self.sync._is_migasfree_printer('Plain Printer Name'))

    def test_get_printer_logical_id(self):
        """Test extraction of logical ID from printer info"""
        self.assertEqual(self.sync._get_printer_logical_id('A__B__C__D__99'), 99)

    def test_mandatory_packages_partial(self):
        """Test mandatory packages logic with partial data"""
        with patch.object(self.sync, 'get_mandatory_packages', return_value={'install': ['pkg1']}), patch.object(
            self.sync, 'uninstall_packages'
        ) as mock_uninstall, patch.object(self.sync, 'install_mandatory_packages') as mock_install:
            self.sync.mandatory_pkgs()
            mock_uninstall.assert_not_called()
            mock_install.assert_called_with(['pkg1'])

    def test_upload_attributes(self):
        """Test upload_attributes evaluates and sends data"""
        mock_props = {'p1': 'v1'}
        mock_eval = {'attr1': 'val1'}
        with patch.object(self.sync, 'get_properties', return_value=mock_props), patch.object(
            self.sync, '_eval_attributes', return_value=mock_eval
        ):
            self.sync.upload_attributes()
            self.sync._url_request.run.assert_called_once()
            args = self.sync._url_request.run.call_args[1]
            self.assertEqual(args['data'], mock_eval)

    def test_upload_faults(self):
        """Test upload_faults evaluates and sends data when rules exist"""
        mock_defs = [{'id': 1}]
        mock_eval = {'fault1': True}
        with patch.object(self.sync, 'get_fault_definitions', return_value=mock_defs), patch.object(
            self.sync, '_eval_faults', return_value=mock_eval
        ):
            self.sync.upload_faults()
            self.sync._url_request.run.assert_called_once()
            args = self.sync._url_request.run.call_args[1]
            self.assertEqual(args['data'], mock_eval)

    def test_upload_faults_empty(self):
        """Test upload_faults does nothing if no definitions"""
        with patch.object(self.sync, 'get_fault_definitions', return_value=None):
            self.sync.upload_faults()
            self.sync._url_request.run.assert_not_called()

    def test_end_synchronization(self):
        """Test end_synchronization sends correct parameters"""
        start_date = '2026-04-10T10:00:00'
        with patch('migasfree_client.utils.get_mfc_release', return_value='1.0'):
            self.sync.end_synchronization(start_date, consumer='test-cmd')
            self.sync._url_request.run.assert_called_once()
            args = self.sync._url_request.run.call_args[1]
            self.assertEqual(args['data']['start_date'], start_date)
            self.assertEqual(args['data']['consumer'], 'test-cmd 1.0')

    @patch('os.path.isfile', return_value=True)
    @patch('os.stat')
    @patch('migasfree_client.utils.read_file', return_value='some errors')
    @patch('os.remove')
    @patch('builtins.open', new_callable=unittest.mock.mock_open)
    def test_upload_old_errors(self, mock_open, mock_remove, mock_read, mock_stat, mock_isfile):
        """Test uploading accumulated errors from previous run"""
        mock_stat.return_value.st_size = 100
        self.sync.ERROR_FILE = '/tmp/errors'
        self.sync.upload_old_errors()

        self.sync._url_request.run.assert_called_once()
        self.assertTrue(mock_remove.called)
        self.assertTrue(mock_open.called)

    @patch('os.stat')
    @patch('migasfree_client.utils.read_file', return_value='new errors')
    @patch('os.remove')
    def test_upload_execution_errors(self, mock_remove, mock_read, mock_stat):
        """Test uploading errors generated during current run"""
        mock_stat.return_value.st_size = 50
        self.sync.ERROR_FILE = '/tmp/errors'

        self.sync.upload_execution_errors()
        self.sync._url_request.run.assert_called_once()
        self.assertTrue(mock_remove.called)

    def test_get_repos_key_success(self):
        """Test fetching and importing repository keys passes deterministic server name"""
        self.sync._url_request.run.return_value = {'public_key': 'gpg-key-content'}
        self.sync.migas_server = 'migasfree.example.com'
        with patch('migasfree_client.utils.write_file', return_value=True), patch.object(
            self.sync, '_check_path', return_value=True
        ):
            self.sync.pms.import_server_key.return_value = True
            result = self.sync.get_repos_key()
            self.assertTrue(result)
            self.sync.pms.import_server_key.assert_called_once()
            self.assertEqual(self.sync.pms.import_server_key.call_args[1].get('server'), 'migasfree.example.com')

    def test_traits_management(self):
        """Test traits fetching, showing and saving to file"""
        mock_traits = [{'prefix': 'p1', 'value': 'v1'}]
        self.sync._quiet = False
        self.sync.console = MagicMock()
        with patch.object(self.sync, 'get_traits', return_value=mock_traits), patch(
            'migasfree_client.utils.write_file'
        ) as mock_write, patch('os.path.isfile', return_value=False):
            result = self.sync._traits(show=True)
            self.assertEqual(result, mock_traits)
            self.assertTrue(mock_write.called)

    @patch('migasfree_client.utils.write_file')
    @patch('migasfree_client.utils.execute', return_value=(0, '', ''))
    def test_events_execution(self, mock_exe, mock_write):
        """Test event execution when traits change"""
        traits_json = json.dumps(
            {'before': [{'prefix': 'p1', 'value': 'v1'}], 'after': [{'prefix': 'p1', 'value': 'v2'}]}
        )
        with tempfile.TemporaryDirectory() as events_dir:
            p1_dir = os.path.join(events_dir, 'p1')
            os.makedirs(p1_dir)
            script_name = 'event.bat' if is_windows() else 'event.sh'
            script_path = os.path.join(p1_dir, script_name)
            with open(script_path, 'w') as f:
                f.write('@echo off\r\nexit /b 0\r\n' if is_windows() else '#!/bin/sh\nexit 0\n')
            if not is_windows():
                os.chmod(script_path, 0o755)

            with patch('migasfree_client.settings.EVENTS_SYNC_PATH', events_dir), patch(
                'migasfree_client.utils.read_file', return_value=traits_json
            ):
                self.sync._events()

        mock_exe.assert_called_once_with([script_path], interactive=False)

    @patch('sys.exit')
    @patch('migasfree_client.cli.sync.MigasFreeSync._init_command')
    @patch('migasfree_client.cli.sync.MigasFreeSync._handle_sync_command')
    def test_run_dispatch_sync(self, mock_handle, mock_init, mock_exit):
        """Test main run method dispatches to sync handler"""
        args = MagicMock()
        args.cmd = 'sync'
        self.sync.run(args)
        mock_handle.assert_called_with(args)

    @patch('sys.exit')
    @patch('migasfree_client.cli.sync.MigasFreeSync._init_command')
    @patch('migasfree_client.cli.sync.MigasFreeSync._handle_sync_command')
    def test_json_option_activation(self, mock_handle, mock_init, mock_exit):
        """Test that --json sets _json, _quiet and settings.JSON_OUTPUT flags"""
        from migasfree_client import settings

        args = MagicMock()
        args.cmd = 'sync'
        args.json = True

        # Verify default _json attribute exists on fresh MigasFreeSync instance
        self.assertFalse(self.sync._json)
        self.sync._quiet = False
        settings.JSON_OUTPUT = False

        self.sync.run(args)

        self.assertTrue(self.sync._json)
        self.assertTrue(self.sync._quiet)
        self.assertTrue(settings.JSON_OUTPUT)

    @patch('sys.exit', side_effect=SystemExit)
    @patch('migasfree_client.cli.sync.MigasFreeSync._init_command')
    def test_run_usage_on_no_cmd(self, mock_init, mock_exit):
        """Test show usage when no command is provided"""
        self.sync.console = MagicMock()
        self.sync.migas_ssl_cert = False
        self.sync._server_info = {}
        with self.assertRaises(SystemExit):
            self.sync.run(None)
        self.assertTrue(self.sync.console.print.called)

    def test_get_devices(self):
        """Test fetching devices from API"""
        mock_devices = [{'id': 1}]
        with patch.object(self.sync.api, 'get_devices', return_value=mock_devices) as mock_get_devices:
            result = self.sync.get_devices()
            self.assertEqual(result, mock_devices)
            mock_get_devices.assert_called_once_with(123, exit_on_error=False)

    @patch('migasfree_client.command.get_network_info', return_value={'ip': '1.1.1.1'})
    @patch('migasfree_client.utils.get_hardware_uuid', return_value='uuid')
    def test_save_computer_success(self, mock_uuid, mock_net):
        """Test computer registration flow"""
        self.sync._url_request.run.return_value = {'id': 123}
        result = self.sync._save_computer('user', 'pass')
        self.assertEqual(result, 123)

    @patch('migasfree_client.availability.check_availability', return_value=(True, 0))
    @patch.object(MigasFreeSync, 'upload_old_errors')
    @patch.object(MigasFreeSync, '_execute_path')
    @patch.object(MigasFreeSync, 'upload_execution_errors')
    def test_cmd_synchronize_interrupted_by_signal(self, mock_upload_errors, mock_exec_path, mock_old, mock_avail):
        """Test cmd_synchronize uploads errors when interrupted by signal (SystemExit EINPROGRESS)"""
        import errno

        mock_exec_path.side_effect = SystemExit(errno.EINPROGRESS)
        with self.assertRaises(SystemExit) as ctx:
            self.sync.cmd_synchronize()
        self.assertEqual(ctx.exception.code, errno.EINPROGRESS)
        mock_upload_errors.assert_called_once()

    @patch('migasfree_client.availability.check_availability', return_value=(True, 0))
    @patch.object(MigasFreeSync, 'upload_old_errors')
    @patch.object(MigasFreeSync, 'upload_attributes')
    @patch.object(MigasFreeSync, 'upload_execution_errors')
    def test_cmd_synchronize_interrupted_by_keyboard(self, mock_upload_errors, mock_attrs, mock_old, mock_avail):
        """Test cmd_synchronize uploads errors on KeyboardInterrupt"""
        with patch.object(self.sync, '_execute_path'):
            mock_attrs.side_effect = KeyboardInterrupt()
            with self.assertRaises(KeyboardInterrupt):
                self.sync.cmd_synchronize()
            mock_upload_errors.assert_called_once()

    @patch('migasfree_client.availability.check_availability', return_value=(True, 0))
    @patch.object(MigasFreeSync, 'upload_old_errors')
    @patch.object(MigasFreeSync, 'upload_attributes')
    @patch.object(MigasFreeSync, 'upload_execution_errors')
    def test_cmd_synchronize_exception_handling(self, mock_upload_errors, mock_attrs, mock_old, mock_avail):
        """Test cmd_synchronize uploads errors on unhandled Exception"""
        with patch.object(self.sync, '_execute_path'):
            mock_attrs.side_effect = ValueError('unexpected test failure')
            with self.assertRaises(ValueError):
                self.sync.cmd_synchronize()
            mock_upload_errors.assert_called_once()

    @patch('os.stat')
    @patch('migasfree_client.utils.read_file', return_value='new errors')
    @patch('os.remove')
    def test_upload_execution_errors_retains_file_on_server_error(self, mock_remove, mock_read, mock_stat):
        """Test that upload_execution_errors preserves ERROR_FILE if server returns error"""
        mock_stat.return_value.st_size = 50
        self.sync.ERROR_FILE = '/tmp/errors'
        self.sync._url_request.run.return_value = {'error': {'info': 'server error', 'code': 500}}
        with patch.object(self.sync, 'operation_failed') as mock_failed, patch.object(
            self.sync, 'operation_ok'
        ) as mock_ok:
            self.sync.upload_execution_errors()
            self.sync._url_request.run.assert_called_once()
            mock_remove.assert_not_called()
            mock_failed.assert_called_once()
            mock_ok.assert_not_called()

    @patch('os.stat')
    @patch('migasfree_client.utils.read_file', return_value='new errors')
    @patch('os.remove')
    def test_upload_execution_errors_success_flow(self, mock_remove, mock_read, mock_stat):
        """Test that upload_execution_errors removes ERROR_FILE on success"""
        mock_stat.return_value.st_size = 50
        self.sync.ERROR_FILE = '/tmp/errors'
        self.sync._url_request.run.return_value = {'status': 'saved'}
        with patch.object(self.sync, 'operation_failed') as mock_failed, patch.object(
            self.sync, 'operation_ok'
        ) as mock_ok:
            self.sync.upload_execution_errors()
            self.sync._url_request.run.assert_called_once()
            mock_remove.assert_called_once_with('/tmp/errors')
            mock_ok.assert_called_once()
            mock_failed.assert_not_called()

    def test_upload_execution_errors_safe_when_empty_or_missing(self):
        """Test upload_execution_errors does not fail when no descriptor and file missing"""
        self.sync._error_file_descriptor = None
        self.sync.ERROR_FILE = '/nonexistent/errors/path'
        # Should not raise any exception
        self.sync.upload_execution_errors()

    def test_handle_sync_command_uses_lock_for_all_subcommands(self):
        """Test all _handle_sync_command branches execute under lock_file_context"""
        branches = [
            ('devices', 'cmd_devices'),
            ('software', 'cmd_software'),
            ('hardware', 'cmd_hardware'),
            ('attributes', 'cmd_attributes'),
            ('faults', 'cmd_faults'),
            (None, 'cmd_synchronize'),
        ]
        for flag, method_name in branches:
            args = MagicMock(
                force_upgrade=False,
                devices=(flag == 'devices'),
                software=(flag == 'software'),
                hardware=(flag == 'hardware'),
                attributes=(flag == 'attributes'),
                faults=(flag == 'faults'),
            )
            with patch('migasfree_client.cli.sync.lock_file_context') as mock_lock, patch.object(
                self.sync, '_check_user_is_root'
            ), patch.object(self.sync, method_name) as mock_method:
                self.sync._pms_status_ok = True
                self.sync._handle_sync_command(args)

                mock_lock.assert_called_once_with(self.sync.CMD, self.sync.LOCK_FILE)
                mock_lock.return_value.__enter__.assert_called_once()
                mock_lock.return_value.__exit__.assert_called_once()
                mock_method.assert_called_once()

    def test_init_command_rebinds_services(self):
        """Test _init_command refreshes services with updated pms and api"""
        new_pms = MagicMock()
        new_api = MagicMock()

        def fake_super_init(sync_self):
            sync_self.pms = new_pms
            sync_self.api = new_api

        with patch(
            'migasfree_client.command.MigasFreeCommand._init_command', autospec=True, side_effect=fake_super_init
        ):
            self.sync._init_command()

        self.assertIs(self.sync.software_service.pms, new_pms)
        self.assertIs(self.sync.software_service.api, new_api)
        self.assertIs(self.sync.hardware_service.api, new_api)

    def test_handle_install_and_purge_pass_package_list(self):
        """Test _handle_install_command and _handle_purge_command pass package lists directly"""
        install_args = MagicMock(pkg_install=['vim', 'curl'])
        purge_args = MagicMock(pkg_purge=['vim', 'curl'])

        with patch('migasfree_client.cli.sync.lock_file_context'), patch.object(
            self.sync, '_check_user_is_root'
        ), patch.object(self.sync, 'cmd_install_package') as mock_install, patch.object(
            self.sync, 'cmd_remove_package'
        ) as mock_remove:
            self.sync._handle_install_command(install_args)
            self.sync._handle_purge_command(purge_args)

        mock_install.assert_called_once_with(['vim', 'curl'])
        mock_remove.assert_called_once_with(['vim', 'curl'])

    def test_events_quotes_shell_metacharacters_and_detects_new_traits(self):
        """Test _events uses shlex.quote for .env and triggers on newly added traits"""
        traits_payload = json.dumps(
            {
                'before': [],
                'after': [{'prefix': 'SSID', 'value': '$(whoami)`id`'}],
            }
        )
        written = {}

        def fake_write(path, content, **kwargs):
            written[path] = content
            return True

        with patch('migasfree_client.utils.read_file', return_value=traits_payload), patch(
            'os.path.isdir', return_value=True
        ), patch('migasfree_client.utils.write_file', side_effect=fake_write), patch.object(
            self.sync, '_run_events'
        ) as mock_run_events:
            self.sync._events()

        from migasfree_client import settings

        env_content = written[settings.EVENTS_ENV_FILE]
        self.assertIn("TRAIT_SSID='$(whoami)`id`'\n", env_content)
        mock_run_events.assert_called_once_with([('SSID', {'before': None, 'after': ['$(whoami)`id`']})])

    def test_upload_software_with_diff_without_json_flag(self):
        """Test upload_software does not raise AttributeError when _json was not set via CLI"""
        self.sync.pms = MagicMock()
        self.sync.console = MagicMock()
        self.sync.software_service = MagicMock()
        self.sync.software_service.compute_diff.return_value = (['vim_1.0_amd64.deb'], '+vim_1.0_amd64.deb', True)
        self.sync.software_service.upload_software.return_value = {'msg': 'Data received'}

        with patch.object(self.sync, 'show_stage'), patch.object(self.sync, '_show_message') as mock_msg, patch.object(
            self.sync, '_handle_response', return_value=True
        ):
            result = self.sync.upload_software(before=[], history='')

        self.assertTrue(result)
        mock_msg.assert_called_once()
        self.sync.console.print.assert_called_once_with('+vim_1.0_amd64.deb')

    def test_upload_software_suppresses_diff_in_quiet_or_json_mode(self):
        """Test upload_software suppresses diff console output in --quiet or --json mode"""
        self.sync.pms = MagicMock()
        self.sync.console = MagicMock()
        self.sync.software_service = MagicMock()
        self.sync.software_service.compute_diff.return_value = (['vim_1.0_amd64.deb'], '+vim_1.0_amd64.deb', True)
        self.sync.software_service.upload_software.return_value = {'msg': 'Data received'}
        self.sync._quiet = True

        with patch.object(self.sync, 'show_stage'), patch.object(self.sync, '_show_message') as mock_msg, patch.object(
            self.sync, '_handle_response', return_value=True
        ):
            self.sync.upload_software(before=[], history='')

        mock_msg.assert_not_called()
        self.sync.console.print.assert_not_called()

    @unittest.skipIf(os.name == 'nt', 'POSIX hook permission and symlink test')
    def test_run_events_blocks_path_traversal_and_unsafe_scripts(self):
        """Test _run_events blocks path traversal keys, symlinks, and world-writable scripts"""
        with tempfile.TemporaryDirectory() as base_dir:
            events_dir = os.path.join(base_dir, 'events.d')
            outside_dir = os.path.join(base_dir, 'pwn')
            os.makedirs(events_dir)
            os.makedirs(outside_dir)

            outside_script = os.path.join(outside_dir, 'exploit.sh')
            with open(outside_script, 'w') as f:
                f.write('#!/bin/sh\nid\n')
            os.chmod(outside_script, 0o755)

            os.symlink(outside_dir, os.path.join(events_dir, 'SYMLINK'))

            unsafe_dir = os.path.join(events_dir, 'SSID')
            os.makedirs(unsafe_dir)
            unsafe_script = os.path.join(unsafe_dir, 'world_writable.sh')
            with open(unsafe_script, 'w') as f:
                f.write('#!/bin/sh\nexit 0\n')
            os.chmod(unsafe_script, 0o777)

            diff = [
                ('../pwn', {'before': None, 'after': ['1']}),
                ('../../../../tmp/pwn', {'before': None, 'after': ['1']}),
                ('SYMLINK', {'before': None, 'after': ['1']}),
                ('SSID', {'before': None, 'after': ['corp']}),
            ]

            with patch('migasfree_client.settings.EVENTS_SYNC_PATH', events_dir), patch.object(
                self.sync, 'show_stage'
            ), patch.object(self.sync, 'operation_ok'), patch(
                'migasfree_client.utils.execute', return_value=(0, '', '')
            ) as mock_exec:
                self.sync._run_events(diff)

            mock_exec.assert_not_called()

    def test_cmd_install_and_remove_json_use_silent_and_exit_on_failure(self):
        """Test install -j / purge -j use install_silent/remove_silent and exit non-zero on failure"""
        import errno

        self.sync._json = True
        self.sync._quiet = True
        self.sync.pms._normalize_packages.return_value = ['vim']
        self.sync.pms.query_all.return_value = []
        self.sync.pms.install_silent.return_value = (False, 'E: Unable to locate package vim')
        self.sync.pms.remove_silent.return_value = (False, 'E: Remove failed')

        install_args = MagicMock(pkg_install=['vim'])
        purge_args = MagicMock(pkg_purge=['vim'])

        with patch('migasfree_client.cli.sync.lock_file_context'), patch.object(
            self.sync, '_check_user_is_root'
        ), patch.object(self.sync, 'upload_software'), patch.object(self.sync, 'upload_execution_errors'), patch.object(
            self.sync, 'end_of_transmission'
        ), patch.object(self.sync, '_report_error') as mock_report:
            with self.assertRaises(SystemExit) as install_ctx:
                self.sync._handle_install_command(install_args)
            self.assertEqual(install_ctx.exception.code, errno.EPROTO)
            self.sync.pms.install_silent.assert_called_once_with(['vim'])
            self.sync.pms.install.assert_not_called()

            with self.assertRaises(SystemExit) as purge_ctx:
                self.sync._handle_purge_command(purge_args)
            self.assertEqual(purge_ctx.exception.code, errno.EPROTO)
            self.sync.pms.remove_silent.assert_called_once_with(['vim'])
            self.sync.pms.remove.assert_not_called()
            self.assertEqual(mock_report.call_count, 2)


if __name__ == '__main__':
    unittest.main()
