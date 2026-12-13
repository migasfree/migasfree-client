import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.cli.tags import MigasFreeTags


class TestMigasFreeTags(unittest.TestCase):
    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    @patch('migasfree_client.url_request.UrlRequest')
    def setUp(self, mock_url_req_class, mock_log_config, mock_config, mock_root):
        self.mock_url_request = MagicMock()
        mock_url_req_class.return_value = self.mock_url_request

        with patch('migasfree_client.utils.get_mfc_project', return_value='test-project'), patch(
            'migasfree_client.utils.get_mfc_computer_name', return_value='test-computer'
        ):
            self.tags = MigasFreeTags()
            self.tags.console = MagicMock()
            self.tags._computer_id = '123'
            self.tags.LOCK_FILE = 'test.lock'
            self.tags.CMD = 'migasfree'
            self.tags._url_request = self.mock_url_request
            self.tags._private_key = 'priv'
            self.tags._public_key = 'pub'
            # Globally mock end_of_transmission to avoid security key reading
            self.tags.end_of_transmission = MagicMock()
            self.tags._check_sign_keys = MagicMock(return_value=True)

    def test_sanitize_valid_tags(self):
        """Test sanitization of valid tag list"""
        tag_list = ['LOC-office1', '"DEP-marketing"']
        result = self.tags._sanitize(tag_list)
        self.assertEqual(result, ['LOC-office1', 'DEP-marketing'])

    @patch('sys.exit')
    @patch('migasfree_client.cli.tags.MigasFreeTags.operation_failed')
    def test_sanitize_invalid_format(self, mock_failed, mock_exit):
        """Test sanitization fails when tag format is incorrect"""
        tag_list = ['invalidtag']
        self.tags._sanitize(tag_list)
        mock_failed.assert_called_once()
        mock_exit.assert_called_once()

    def test_sanitize_empty_tags(self):
        """Test sanitization of empty string tags"""
        tag_list = ['', ' ', '""', '"  "']
        result = self.tags._sanitize(tag_list)
        self.assertEqual(result, [])

    @patch('sys.exit')
    @patch('migasfree_client.cli.tags.MigasFreeTags._init_command')
    @patch('migasfree_client.cli.tags.lock_file_context')
    def test_run_set_tags_empty(self, mock_lock, mock_init, mock_exit):
        """Test run dispatcher for unsetting/clearing tags via empty string"""
        args = MagicMock()
        args.set = ['']
        args.get = False
        args.communicate = False
        args.cmd = 'tags'

        with patch.object(self.tags, 'set_tags') as mock_set, patch.object(self.tags, '_apply_rules') as mock_apply:
            self.tags.run(args)
            self.assertEqual(self.tags._tags, [])
            self.assertFalse(self.tags._interactive)
            mock_set.assert_called_once()
            mock_apply.assert_called_once()

    @patch('sys.stdin.isatty', return_value=False)
    def test_select_tags_non_interactive(self, mock_isatty):
        """Test tag selection returns assigned tags when non-interactive (no TTY)"""
        available = {'LOC': ['LOC-office1', 'LOC-office2'], 'DEP': ['DEP-marketing']}
        assigned = ['LOC-office1']

        selected = self.tags._select_tags(assigned, available)
        self.assertEqual(selected, ['LOC-office1'])

    @patch('sys.stdin.isatty', return_value=True)
    def test_select_tags_interactive_toggle(self, mock_isatty):
        """Test tag selection interactive toggle and confirm via Enter"""
        available = {'LOC': ['LOC-office1', 'LOC-office2'], 'DEP': ['DEP-marketing']}
        assigned = ['LOC-office1']

        # Items sorted by type, tag:
        # 1: DEP-marketing (active: False)
        # 2: LOC-office1 (active: True)
        # 3: LOC-office2 (active: False)
        # We toggle '1', then confirm with ''
        with patch('builtins.input', side_effect=['1', '']):
            selected = self.tags._select_tags(assigned, available)

        self.assertEqual(selected, ['DEP-marketing', 'LOC-office1'])

    @patch('sys.stdin.isatty', return_value=True)
    def test_select_tags_interactive_all_and_none(self, mock_isatty):
        """Test interactive 'all' and 'none' commands"""
        available = {'LOC': ['LOC-office1', 'LOC-office2']}
        assigned = []

        with patch('builtins.input', side_effect=['all', '']):
            selected = self.tags._select_tags(assigned, available)
        self.assertEqual(selected, ['LOC-office1', 'LOC-office2'])

        with patch('builtins.input', side_effect=['all', 'none', '']):
            selected = self.tags._select_tags(['LOC-office1'], available)
        self.assertEqual(selected, [])

    @patch('sys.exit', side_effect=SystemExit)
    @patch('sys.stdin.isatty', return_value=True)
    def test_select_tags_interactive_abort(self, mock_isatty, mock_exit):
        """Test aborting interactive tag selection"""
        available = {'LOC': ['LOC-office1']}
        assigned = ['LOC-office1']

        with patch('builtins.input', return_value='q'), self.assertRaises(SystemExit):
            self.tags._select_tags(assigned, available)
        mock_exit.assert_called_once()

    @patch('sys.exit', side_effect=SystemExit)
    def test_select_tags_empty_available(self, mock_exit):
        """Test select tags when no available tags"""
        with self.assertRaises(SystemExit):
            self.tags._select_tags([], {})
        mock_exit.assert_called_once()

    def test_get_assigned_tags(self):
        """Test getting assigned tags from API"""
        with patch.object(self.tags.api, 'get_assigned_tags') as mock_api:
            mock_api.return_value = ['T1']
            self.tags.get_assigned_tags()
            mock_api.assert_called_with('123')

    def test_get_available_tags(self):
        """Test getting available tags from API"""
        with patch.object(self.tags.api, 'get_available_tags') as mock_api:
            mock_api.return_value = {'T': ['T1']}
            self.tags.get_available_tags()
            mock_api.assert_called_with('123', exit_on_error=False)

    @patch('migasfree_client.cli.tags.MigasFreeSync')
    def test_apply_rules(self, mock_sync_class):
        """Test applying rules initializes MigasFreeSync and calls its methods"""
        mock_sync_instance = mock_sync_class.return_value
        self.tags.pms = MagicMock()
        rules = {'remove': ['pkg1'], 'preinstall': ['pkg2'], 'install': ['pkg3']}
        self.tags._apply_rules(rules)
        mock_sync_instance._init_command.assert_called_once()
        mock_sync_instance.upload_attributes.assert_called_once()
        mock_sync_instance.create_repositories.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.cli.tags.MigasFreeTags._init_command')
    @patch('migasfree_client.cli.tags.lock_file_context')
    def test_run_set_tags(self, mock_lock, mock_init, mock_exit):
        """Test run dispatcher for setting tags"""
        args = MagicMock()
        args.set = ['T1-V1']
        args.get = False
        args.communicate = None
        args.cmd = 'tags'

        with patch.object(self.tags, 'set_tags') as mock_set, patch.object(self.tags, '_apply_rules') as mock_apply:
            self.tags.run(args)
            mock_set.assert_called_once()
            mock_apply.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.cli.tags.MigasFreeTags._init_command')
    @patch('migasfree_client.cli.tags.lock_file_context')
    def test_run_set_tags_interactive_applies_rules(self, mock_lock, mock_init, mock_exit):
        """Test interactive --set (args.set == []) still applies returned rules"""
        args = MagicMock()
        args.set = []
        args.get = False
        args.communicate = None
        args.cmd = 'tags'

        with patch.object(
            self.tags, 'set_tags', return_value={'remove': [], 'preinstall': [], 'install': []}
        ) as mock_set, patch.object(self.tags, '_apply_rules') as mock_apply:
            self.tags.run(args)
            mock_set.assert_called_once()
            mock_apply.assert_called_once()
            mock_lock.assert_called_once()

    @patch('sys.exit')
    @patch('migasfree_client.cli.tags.MigasFreeTags._init_command')
    def test_run_set_tags_executes_inside_lock(self, mock_init, mock_exit):
        """Test set_tags runs inside lock_file_context before _apply_rules"""
        events = []

        class RecordingLock:
            def __init__(self, *_args):
                pass

            def __enter__(self):
                events.append('lock_enter')

            def __exit__(self, *_args):
                events.append('lock_exit')

        args = MagicMock()
        args.set = ['T1-V1']
        args.get = False
        args.communicate = None
        args.cmd = 'tags'

        with patch('migasfree_client.cli.tags.lock_file_context', RecordingLock), patch.object(
            self.tags,
            'set_tags',
            side_effect=lambda: events.append('set_tags') or {'remove': [], 'preinstall': [], 'install': []},
        ), patch.object(self.tags, '_apply_rules', side_effect=lambda _r: events.append('apply_rules')):
            self.tags.run(args)

        self.assertEqual(events, ['lock_enter', 'set_tags', 'apply_rules', 'lock_exit'])

    def test_set_tags_success(self):
        """Test set_tags successful flow"""
        self.tags._tags = ['T1-V1']
        with patch.object(self.tags.api, 'upload_tags') as mock_api:
            mock_api.return_value = {'remove': [], 'preinstall': [], 'install': []}
            self.tags.set_tags()
            mock_api.assert_called_with('123', ['T1-V1'], exit_on_error=False)

    @patch('sys.exit')
    @patch('migasfree_client.cli.tags.MigasFreeTags._init_command')
    def test_run_get_tags_suppresses_headers_and_disables_markup(self, mock_init, mock_exit):
        """Test tags -g suppresses config/blank lines and prints pure JSON with markup=False"""
        import json

        args = MagicMock()
        args.get = True
        args.set = None
        args.communicate = None
        args.quiet = False
        args.debug = False
        args.json = False
        args.cmd = 'tags'

        assigned = ['LOC-[office]']
        available = {'LOC': ['LOC-[office]']}
        with patch.object(self.tags, '_show_config_options') as mock_cfg, patch.object(
            self.tags, 'get_assigned_tags', return_value=assigned
        ), patch.object(self.tags, 'get_available_tags', return_value=available):
            self.tags.run(args)

        mock_cfg.assert_not_called()
        self.tags.console.print.assert_called_once_with(
            json.dumps({'assigned': assigned, 'available': available}, ensure_ascii=False),
            soft_wrap=True,
            markup=False,
        )


if __name__ == '__main__':
    unittest.main()
