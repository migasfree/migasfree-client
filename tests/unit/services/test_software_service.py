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
Unit tests for SoftwareService.
"""

import unittest
from unittest.mock import MagicMock, mock_open, patch

from migasfree_client.services.software import SoftwareService


class TestSoftwareService(unittest.TestCase):
    """Test suite for SoftwareService."""

    def setUp(self):
        self.mock_pms = MagicMock()
        self.mock_api = MagicMock()
        self.service = SoftwareService(
            pms=self.mock_pms,
            api=self.mock_api,
        )

    @patch('os.path.isfile', return_value=True)
    @patch('os.stat')
    def test_software_history_with_diff(self, mock_stat, mock_isfile):
        mock_stat.return_value.st_size = 100
        mock_file_content = 'pkg1\npkg2\n'

        with patch('builtins.open', mock_open(read_data=mock_file_content)), patch(
            'migasfree_client.utils.compare_lists', return_value=['+pkg3', '-pkg1']
        ):
            history = SoftwareService.software_history(['pkg2', 'pkg3'])
            self.assertEqual(history['installed'], ['+pkg3'])
            self.assertEqual(history['uninstalled'], ['-pkg1'])

    @patch('os.path.isfile', return_value=True)
    @patch('os.stat')
    @patch('migasfree_client.utils.read_file', return_value=b'0ad_0.27.0-2+b1_amd64.deb\npkg1\n')
    def test_software_history_handles_bytes(self, mock_read, mock_stat, mock_isfile):
        mock_stat.return_value.st_size = 100
        history = SoftwareService.software_history(['0ad_0.27.0-2+b1_amd64.deb', 'pkg2'])
        self.assertEqual(history['installed'], ['+pkg2'])
        self.assertEqual(history['uninstalled'], ['-pkg1'])

    @patch('os.path.isfile', return_value=True)
    @patch('os.stat')
    @patch('migasfree_client.utils.read_file', return_value='pkgC\npkgA\npkgB\n')
    def test_software_history_unsorted_identical(self, mock_read, mock_stat, mock_isfile):
        mock_stat.return_value.st_size = 100
        history = SoftwareService.software_history(['pkgB', 'pkgC', 'pkgA'])
        self.assertEqual(history, {})

    @patch('os.path.isfile', return_value=True)
    @patch('os.stat')
    @patch('migasfree_client.utils.read_file', return_value='pkgC\npkgA\npkgB\n')
    def test_software_history_unsorted_with_diff(self, mock_read, mock_stat, mock_isfile):
        mock_stat.return_value.st_size = 100
        history = SoftwareService.software_history(['pkgB', 'pkgD', 'pkgA'])
        self.assertEqual(history['installed'], ['+pkgD'])
        self.assertEqual(history['uninstalled'], ['-pkgC'])

    @patch('os.path.isfile', return_value=False)
    def test_software_history_no_file(self, mock_isfile):
        history = SoftwareService.software_history(['pkg1'])
        self.assertEqual(history, {})

    def test_create_repositories_success(self):
        self.mock_pms.create_repos.return_value = True

        res = self.service.create_repositories('https', 'server.migasfree.org', ['repo1'])

        self.assertTrue(res)
        self.mock_pms.create_repos.assert_called_once_with('https', 'server.migasfree.org', ['repo1'])

    def test_create_repositories_failure(self):
        self.mock_pms.create_repos.return_value = False

        res = self.service.create_repositories('https', 'server.migasfree.org', ['repo1'])

        self.assertFalse(res)

    def test_clean_pms_cache_success(self):
        self.mock_pms.clean_all.return_value = True

        res = self.service.clean_pms_cache()

        self.assertTrue(res)

    def test_clean_pms_cache_failure(self):
        self.mock_pms.clean_all.return_value = False

        res = self.service.clean_pms_cache()

        self.assertFalse(res)

    def test_uninstall_packages_success(self):
        self.mock_pms.remove_silent.return_value = (True, '')

        ret, error = self.service.uninstall_packages(['pkg1'])

        self.assertTrue(ret)
        self.assertEqual(error, '')

    def test_uninstall_packages_failure(self):
        self.mock_pms.remove_silent.return_value = (False, 'Package locked')

        ret, error = self.service.uninstall_packages(['pkg1'])

        self.assertFalse(ret)
        self.assertEqual(error, 'Package locked')

    def test_install_mandatory_packages_success(self):
        self.mock_pms.install_silent.return_value = (True, '')

        ret, _error = self.service.install_mandatory_packages(['pkg1'])

        self.assertTrue(ret)

    def test_install_mandatory_packages_failure(self):
        self.mock_pms.install_silent.return_value = (False, 'Broken deps')

        ret, error = self.service.install_mandatory_packages(['pkg1'])

        self.assertFalse(ret)
        self.assertEqual(error, 'Broken deps')

    def test_update_packages_success(self):
        self.mock_pms.update_silent.return_value = (True, '')

        ret, _error = self.service.update_packages()

        self.assertTrue(ret)

    def test_update_packages_failure(self):
        self.mock_pms.update_silent.return_value = (False, 'No space left')

        ret, error = self.service.update_packages()

        self.assertFalse(ret)
        self.assertEqual(error, 'No space left')

    @patch('migasfree_client.utils.compare_lists', return_value=['+pkg2', '-pkg1'])
    def test_compute_diff_with_changes(self, mock_compare):
        self.mock_pms.query_all.return_value = ['pkg2', 'pkg3']
        history = {'installed': ['+pkg0']}

        after, updated_history, has_diff = self.service.compute_diff(['pkg1'], history)

        self.assertTrue(has_diff)
        self.assertEqual(after, ['pkg2', 'pkg3'])
        self.assertIn('+pkg2', updated_history['installed'])
        self.assertIn('-pkg1', updated_history['uninstalled'])

    @patch('migasfree_client.utils.write_file')
    def test_upload_software_with_api(self, mock_write):
        self.mock_api.upload_software.return_value = {'status': 'ok'}
        history = {'installed': ['+pkg2'], 'uninstalled': ['-pkg1']}

        res = self.service.upload_software(
            computer_id=123,
            inventory=['pkg2', 'pkg3'],
            history=history,
        )

        self.assertEqual(res, {'status': 'ok'})
        self.mock_api.upload_software.assert_called_once_with(
            {'id': 123, 'inventory': ['pkg2', 'pkg3'], 'history': history},
            exit_on_error=False,
        )
        mock_write.assert_called_once()

    def test_upload_software_no_api_raises(self):
        self.service.api = None

        with self.assertRaises(RuntimeError):
            self.service.upload_software(
                computer_id=123,
                inventory=['pkg1'],
                history={},
            )


if __name__ == '__main__':
    unittest.main()
