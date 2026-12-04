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

import contextlib
import errno
import gettext
import json
import logging
import os
import sys

from .. import utils

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class HardwareService:
    """Service responsible for querying hardware requirements and collecting/uploading inventory."""

    def __init__(self, api=None, console=None, is_windows_fn=None):
        self.api = api
        self.console = console
        self.is_windows = is_windows_fn or utils.is_windows

    def _status_context(self):
        if self.console and hasattr(self.console, 'status'):
            return self.console.status('')

        @contextlib.contextmanager
        def _dummy():
            yield

        return _dummy()

    def capture_is_required(self, computer_id, on_failed=None):
        """Check whether the server requires a hardware inventory capture."""
        with self._status_context():
            response = self.api.get_hardware_required(computer_id, exit_on_error=False)
            logger.debug('Response hardware_capture_is_required: %s', response)

        if isinstance(response, dict) and 'error' in response:
            if on_failed:
                on_failed(response['error']['info'])
            sys.exit(errno.ENODATA)

        return response.get('capture', False)

    def update_inventory(self, computer_id, on_stage=None, on_ok=None, on_error=None):
        """Capture and upload hardware inventory to the server."""
        if on_stage:
            on_stage(_('Capturing hardware information...'))

        if self.is_windows():
            cmd = ['lshw', '--json']
            env = None
        else:
            cmd = ['lshw', '-json']
            env = os.environ.copy()
            env['LC_ALL'] = 'C'

        with self._status_context():
            ret, output, error = utils.execute(cmd, interactive=False, env=env)

        if ret == 0:
            if on_ok:
                on_ok()
        else:
            if on_error:
                on_error(_('lshw command failed: %s') % error)
            return False

        try:
            hardware = json.loads(output)
        except ValueError as e:
            if on_stage:
                on_stage(_('Parsing hardware information...'))
            if on_error:
                on_error(f'{_("Hardware information")}: {e!s}')
            return False

        logger.debug('Hardware inventory: %s', hardware)

        if on_stage:
            on_stage(_('Sending hardware information...'))

        response = self.api.upload_hardware(
            {'id': computer_id, 'hardware': hardware},
            exit_on_error=False,
        )
        logger.debug('Response upload_hardware: %s', response)

        if isinstance(response, dict) and 'error' in response:
            if on_error:
                on_error(response['error']['info'])
            return False

        if on_ok:
            on_ok()
        return True
