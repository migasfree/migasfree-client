import errno
import os
import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.cli.upload import MigasFreeUpload


class TestMigasFreeUpload(unittest.TestCase):
    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    def setUp(self, mock_log_config, mock_config, mock_root):
        self.upload = MigasFreeUpload()
        self.upload.console = MagicMock()
        self.upload.packager_project = 'test-proj'
        self.upload.packager_store = 'test-store'
        self.upload.packager_user = 'test-user'
        self.upload.packager_pwd = 'test-pass'
        self.upload._private_key = 'priv'
        self.upload._public_key = 'pub'

    @patch('migasfree_client.utils.is_root_user', return_value=True)
    @patch('migasfree_client.utils.get_config', return_value={})
    @patch('migasfree_client.command.logging.config.dictConfig')
    def test_init_has_no_network_side_effects(self, mock_log_config, mock_config, mock_root):
        """Test MigasFreeUpload.__init__ does not perform network calls or _ssl_cert"""
        with patch.object(MigasFreeUpload, '_ssl_cert') as mock_ssl, patch.object(
            MigasFreeUpload, '_init_url_request'
        ) as mock_init_req:
            instance = MigasFreeUpload()

        mock_ssl.assert_not_called()
        mock_init_req.assert_not_called()
        self.assertEqual(instance.PRIVATE_KEY, 'packager.pri')

    @patch('os.path.isfile', return_value=True)
    @patch('migasfree_client.cli.upload.build_magic')
    @patch('migasfree_client.cli.upload.MigasFreeUpload._check_sign_keys')
    def test_upload_file_success(self, mock_check, mock_magic, mock_isfile):
        """Test successful single file upload"""
        self.upload._file = 'archive.pkg'
        mock_magic.return_value.file.return_value = 'application/x-debian-package'
        self.upload.pms = MagicMock()
        self.upload.pms._mimetype = ['application/x-debian-package']
        self.upload._url_request = MagicMock()
        self.upload._url_request.run.return_value = {'id': 1}

        with patch.object(self.upload, '_create_repository', return_value=True):
            result = self.upload._upload_file()
            self.assertTrue(result)
            self.upload._url_request.run.assert_called_once()

    @patch('os.path.isfile', return_value=False)
    def test_upload_file_not_found(self, mock_isfile):
        """Test upload fails if file does not exist"""
        self.upload._file = 'missing.pkg'
        with self.assertRaises(SystemExit) as cm:
            self.upload._upload_file()
        self.assertEqual(cm.exception.code, errno.ENOENT)

    @patch('os.path.isdir', return_value=True)
    @patch('os.walk', return_value=[('/dir', [], ['file1.pkg'])])
    @patch('os.path.isfile', return_value=True)
    @patch('migasfree_client.cli.upload.MigasFreeUpload._check_sign_keys')
    def test_upload_set_success(self, mock_check, mock_isfile, mock_walk, mock_isdir):
        """Test successful directory (package set) upload"""
        self.upload._directory = '/dir'
        self.upload._url_request = MagicMock()
        self.upload._url_request.run.return_value = {'id': 1}
        with patch.object(self.upload, '_create_repository', return_value=True):
            result = self.upload._upload_set()
            self.assertTrue(result)
            self.upload._url_request.run.assert_called()

    def test_create_repository_success(self):
        """Test triggering repository creation on server"""
        self.upload._file = 'file.pkg'
        self.upload._url_request = MagicMock()
        self.upload._url_request.run.return_value = {'status': 'ok'}
        result = self.upload._create_repository()
        self.assertTrue(result)
        self.upload._url_request.run.assert_called_once()

    @patch('builtins.input', side_effect=['user', 'proj', 'store'])
    @patch('getpass.getpass', return_value='pass')
    def test_left_parameters(self, mock_getpass, mock_input):
        """Test interactive parameter collection"""
        self.upload.packager_user = None
        self.upload.packager_pwd = None
        self.upload.packager_project = None
        self.upload.packager_store = None
        self.upload._left_parameters()
        self.assertEqual(self.upload.packager_user, 'user')
        self.assertEqual(self.upload.packager_pwd, 'pass')

    @patch('sys.exit')
    @patch('migasfree_client.cli.upload.MigasFreeUpload._init_command')
    @patch('migasfree_client.cli.upload.lock_file_context')
    def test_run_file_upload(self, mock_lock, mock_init, mock_exit):
        """Test CLI run dispatch for file upload"""
        args = MagicMock()
        args.file = 'test.pkg'
        args.dir = None
        args.user = 'u'
        args.password = 'p'
        args.project = 'pr'
        args.store = 'st'

        with patch.object(self.upload, '_upload_file') as mock_up:
            self.upload.run(args)
            mock_up.assert_called_once()
            self.assertEqual(self.upload.packager_user, 'u')
            self.assertEqual(self.upload.packager_pwd, 'p')

    def test_save_sign_keys_uses_packager_endpoint_and_project(self):
        """Test _save_sign_keys calls get_packager_keys with packager_project"""
        self.upload.auto_register_user = 'test-user'
        self.upload.migas_project = 'client-proj'
        self.upload.packager_project = 'packager-proj'
        with patch.object(
            self.upload.api,
            'get_packager_keys',
            return_value={'migasfree-packager.pri': 'PRIV', 'migasfree-server.pub': 'PUB'},
        ) as mock_packager_keys, patch.object(self.upload.api, 'get_project_keys') as mock_project_keys, patch.object(
            self.upload, '_check_path', return_value=True
        ), patch.object(self.upload, '_write_key_file') as mock_write:
            res = self.upload._save_sign_keys('test-user', 'test-pass')

        self.assertTrue(res)
        mock_packager_keys.assert_called_once_with(
            username='test-user',
            password='test-pass',
            project='packager-proj',
            exit_on_error=False,
        )
        mock_project_keys.assert_not_called()
        self.assertEqual(mock_write.call_count, 2)

    @patch('os.path.isfile', return_value=True)
    @patch('migasfree_client.cli.upload.MigasFreeUpload._check_sign_keys', return_value=False)
    def test_upload_file_exits_when_sign_keys_fail(self, mock_check, mock_isfile):
        """Test _upload_file exits with EPERM if _check_sign_keys returns False"""
        self.upload._file = 'archive.pkg'
        with self.assertRaises(SystemExit) as cm:
            self.upload._upload_file()
        self.assertEqual(cm.exception.code, errno.EPERM)

    @patch('os.path.isdir', return_value=True)
    @patch('migasfree_client.cli.upload.MigasFreeUpload._check_sign_keys', return_value=False)
    def test_upload_set_exits_when_sign_keys_fail(self, mock_check, mock_isdir):
        """Test _upload_set exits with EPERM if _check_sign_keys returns False"""
        self.upload._directory = '/dir'
        with self.assertRaises(SystemExit) as cm:
            self.upload._upload_set()
        self.assertEqual(cm.exception.code, errno.EPERM)

    @patch('sys.exit')
    @patch('migasfree_client.cli.upload.lock_file_context')
    def test_run_binds_packager_project_to_url_request_and_api(self, mock_lock, mock_exit):
        """Test run() binds packager_project (not local OS migas_project) onto UrlRequest and API"""
        self.upload.migas_project = 'Ubuntu-24.04'
        args = MagicMock(
            file=None,
            dir='/tmp/my-pset/',
            user='u',
            password='p',
            project='Windows-11',
            store='st',
            quiet=True,
            debug=False,
            json=False,
        )

        with patch.object(self.upload, '_ssl_cert'), patch.object(self.upload, '_init_mtls'), patch.object(
            self.upload, 'pms_selection'
        ), patch.object(self.upload, 'get_server_info'), patch.object(self.upload, '_upload_set') as mock_upload_set:
            self.upload.run(args)

        self.assertEqual(self.upload._directory, os.path.normpath('/tmp/my-pset/'))
        self.assertEqual(self.upload._url_request._project, 'Windows-11')
        self.assertEqual(self.upload.api.project, 'Windows-11')
        mock_upload_set.assert_called_once()

    @patch('os.path.isdir', return_value=True)
    @patch('os.walk', return_value=[('/tmp/my-pset', [], ['pkg1.deb'])])
    @patch('os.path.isfile', return_value=True)
    @patch('migasfree_client.cli.upload.MigasFreeUpload._check_sign_keys', return_value=True)
    def test_upload_set_sends_basename_to_upload_set_and_create_repository(
        self, mock_check, mock_isfile, mock_walk, mock_isdir
    ):
        """Test _upload_set and _create_repository send clean PackageSet basename instead of raw directory path"""
        self.upload._file = None
        self.upload._directory = '/tmp/my-pset'
        with patch.object(self.upload.api, 'upload_set', return_value={'msg': 'ok'}) as mock_up_set, patch.object(
            self.upload.api, 'create_repository', return_value={'msg': 'ok'}
        ) as mock_repo:
            self.assertTrue(self.upload._upload_set())

        self.assertEqual(mock_up_set.call_args[1]['data']['packageset'], 'my-pset')
        self.assertEqual(mock_repo.call_args[1]['data']['packageset'], 'my-pset')

    @patch('sys.exit', side_effect=SystemExit(errno.EINVAL))
    def test_run_without_file_or_dir_exits_with_einval(self, mock_exit):
        """Test run() prints usage examples and exits with EINVAL when neither -f nor -r is given"""
        args = MagicMock(file=None, dir=None)
        with patch.object(self.upload, '_usage_examples') as mock_examples, self.assertRaises(SystemExit) as ctx:
            self.upload.run(args)

        self.assertEqual(ctx.exception.code, errno.EINVAL)
        mock_examples.assert_called_once()


if __name__ == '__main__':
    unittest.main()
