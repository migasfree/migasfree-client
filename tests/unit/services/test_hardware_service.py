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
Unit tests for HardwareService.
"""

import unittest
from unittest.mock import MagicMock, patch

from migasfree_client.services.hardware import (
    HardwareCaptureError,
    HardwareParseError,
    HardwareService,
    HardwareServiceError,
    HardwareUploadError,
)


class TestHardwareService(unittest.TestCase):
    """Test suite for HardwareService."""

    def setUp(self):
        self.mock_api = MagicMock()
        self.service = HardwareService(
            api=self.mock_api,
            is_windows_fn=lambda: False,
        )

    def test_capture_is_required_true(self):
        self.mock_api.get_hardware_required.return_value = {'capture': True}
        res = self.service.capture_is_required(123)
        self.assertTrue(res)
        self.mock_api.get_hardware_required.assert_called_once_with(123, exit_on_error=False)

    def test_capture_is_required_false(self):
        self.mock_api.get_hardware_required.return_value = {'capture': False}
        res = self.service.capture_is_required(123)
        self.assertFalse(res)

    def test_capture_is_required_error(self):
        self.mock_api.get_hardware_required.return_value = {'error': {'info': 'Device not found'}}

        with self.assertRaises(HardwareServiceError) as cm:
            self.service.capture_is_required(123)

        self.assertEqual(str(cm.exception), 'Device not found')

    @patch('migasfree_client.utils.execute', return_value=(0, '{"cpu": "intel"}', ''))
    def test_capture_inventory_success_linux(self, mock_exe):
        hardware = self.service.capture_inventory()

        self.assertEqual(hardware, {'cpu': 'intel'})
        mock_exe.assert_called_once()
        cmd, kwargs = mock_exe.call_args[0][0], mock_exe.call_args[1]
        self.assertEqual(cmd, ['lshw', '-json'])
        self.assertEqual(kwargs['env']['LC_ALL'], 'C')

    @patch('migasfree_client.utils.execute', return_value=(0, '{"cpu": "amd"}', ''))
    def test_capture_inventory_success_windows(self, mock_exe):
        win_service = HardwareService(
            api=self.mock_api,
            is_windows_fn=lambda: True,
        )
        hardware = win_service.capture_inventory()

        self.assertEqual(hardware, {'cpu': 'amd'})
        cmd, kwargs = mock_exe.call_args[0][0], mock_exe.call_args[1]
        self.assertEqual(cmd, ['lshw', '--json'])
        self.assertIsNone(kwargs['env'])

    @patch('migasfree_client.utils.execute', return_value=(1, '', 'Command not found'))
    def test_capture_inventory_command_failure(self, mock_exe):
        with self.assertRaises(HardwareCaptureError) as cm:
            self.service.capture_inventory()

        self.assertEqual(str(cm.exception), 'Command not found')

    @patch('migasfree_client.utils.execute', return_value=(0, 'INVALID JSON', ''))
    def test_capture_inventory_json_parse_error(self, mock_exe):
        with self.assertRaises(HardwareParseError):
            self.service.capture_inventory()

    def test_upload_inventory_success(self):
        self.mock_api.upload_hardware.return_value = {'status': 'ok'}
        res = self.service.upload_inventory(123, {'cpu': 'intel'})

        self.assertTrue(res)
        self.mock_api.upload_hardware.assert_called_once_with(
            {'id': 123, 'hardware': {'cpu': 'intel'}},
            exit_on_error=False,
        )

    def test_upload_inventory_error(self):
        self.mock_api.upload_hardware.return_value = {'error': {'info': 'Server error'}}

        with self.assertRaises(HardwareUploadError) as cm:
            self.service.upload_inventory(123, {'cpu': 'intel'})

        self.assertEqual(str(cm.exception), 'Server error')


if __name__ == '__main__':
    unittest.main()
