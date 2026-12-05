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
Hardware inventory collection and upload service.
"""

import json
import logging
import os

from .. import utils

logger = logging.getLogger('migasfree_client')


class HardwareServiceError(Exception):
    """Base exception for hardware service errors."""


class HardwareCaptureError(HardwareServiceError):
    """Raised when the hardware capture command fails."""


class HardwareParseError(HardwareServiceError):
    """Raised when hardware capture output cannot be parsed as JSON."""


class HardwareUploadError(HardwareServiceError):
    """Raised when uploading hardware inventory to the server fails."""


class HardwareService:
    """Service responsible for querying hardware requirements and collecting/uploading inventory."""

    def __init__(self, api=None, is_windows_fn=None):
        self.api = api
        self.is_windows = is_windows_fn or utils.is_windows

    def capture_is_required(self, computer_id):
        """Check whether the server requires a hardware inventory capture."""
        response = self.api.get_hardware_required(computer_id, exit_on_error=False)
        logger.debug('Response hardware_capture_is_required: %s', response)

        if isinstance(response, dict) and 'error' in response:
            raise HardwareServiceError(response['error']['info'])

        return response.get('capture', False)

    def capture_inventory(self):
        """Capture and parse hardware inventory using lshw."""
        if self.is_windows():
            cmd = ['lshw', '--json']
            env = None
        else:
            cmd = ['lshw', '-json']
            env = os.environ.copy()
            env['LC_ALL'] = 'C'

        ret, output, error = utils.execute(cmd, interactive=False, env=env)
        if ret != 0:
            raise HardwareCaptureError(error)

        try:
            hardware = json.loads(output)
        except ValueError as exc:
            raise HardwareParseError(str(exc)) from exc

        logger.debug('Hardware inventory: %s', hardware)
        return hardware

    def upload_inventory(self, computer_id, hardware):
        """Upload captured hardware inventory to the server."""
        response = self.api.upload_hardware(
            {'id': computer_id, 'hardware': hardware},
            exit_on_error=False,
        )
        logger.debug('Response upload_hardware: %s', response)

        if isinstance(response, dict) and 'error' in response:
            raise HardwareUploadError(response['error']['info'])

        return True
