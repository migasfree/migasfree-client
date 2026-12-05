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
Software package management and inventory upload service.
"""

import gettext
import logging
import os

from .. import settings, utils

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class SoftwareService:
    """Service responsible for PMS package operations and inventory synchronization."""

    def __init__(self, pms=None, api=None, console=None):
        self.pms = pms
        self.api = api
        self.console = console

    @staticmethod
    def software_history(software):
        """Calculate historical diff of locally managed packages."""
        history = {}

        if os.path.isfile(settings.SOFTWARE_FILE) and os.stat(settings.SOFTWARE_FILE).st_size:
            content = utils.read_file(settings.SOFTWARE_FILE, 'r')
            if isinstance(content, bytes):
                content = content.decode('utf-8', errors='replace')
            diff_software = utils.compare_lists(
                content.splitlines(),
                software,
            )

            if diff_software:
                history = {
                    'installed': [x for x in diff_software if x.startswith('+')],
                    'uninstalled': [x for x in diff_software if x.startswith('-')],
                }
                logger.debug('Software diff: %s', history)

        return history

    def create_repositories(self, protocol, server, repositories, on_stage=None, on_ok=None, on_error=None):
        """Configure repositories via PMS."""
        if on_stage:
            on_stage(_('Creating repositories...'))

        ret = self.pms.create_repos(protocol, server, repositories)

        if ret:
            if on_ok:
                on_ok()
        else:
            if on_error:
                on_error(_('Error creating repositories: %s') % repositories)

        return ret

    def clean_pms_cache(self, on_stage=None, on_ok=None, on_error=None):
        """Clean package management system cache."""
        if on_stage:
            on_stage(_('Getting repositories metadata...'))

        ret = self.pms.clean_all()

        if ret:
            if on_ok:
                on_ok()
        else:
            if on_error:
                on_error(_('Error getting repositories metadata'))

        return ret

    def uninstall_packages(self, packages, on_stage=None, on_ok=None, on_error=None):
        """Uninstall specified packages silently."""
        if on_stage:
            on_stage(_('Uninstalling packages...'))

        ret, error = self.pms.remove_silent(packages)

        if ret:
            if on_ok:
                on_ok()
        else:
            if on_error:
                on_error(_('Error uninstalling packages: %s') % error)

        return ret, error

    def install_mandatory_packages(self, packages, on_stage=None, on_ok=None, on_error=None):
        """Install mandatory packages silently."""
        if on_stage:
            on_stage(_('Installing mandatory packages...'))

        ret, error = self.pms.install_silent(packages)

        if ret:
            if on_ok:
                on_ok()
        else:
            if on_error:
                on_error(_('Error installing packages: %s') % error)

        return ret, error

    def update_packages(self, on_stage=None, on_ok=None, on_error=None):
        """Update system packages silently."""
        if on_stage:
            on_stage(_('Updating packages...'))

        ret, error = self.pms.update_silent()

        if ret:
            if on_ok:
                on_ok()
        else:
            if on_error:
                on_error(_('Error updating packages: %s') % error)

        return ret, error

    def upload_software(
        self,
        computer_id,
        before,
        history,
        on_stage=None,
        on_diff=None,
        api_call=None,
        handle_response=None,
    ):
        """Compare installed software, update history, and upload inventory to server."""
        after = self.pms.query_all()

        diff_software = utils.compare_lists(before, after)
        if diff_software:
            data = {
                'installed': [x for x in diff_software if x.startswith('+')],
                'uninstalled': [x for x in diff_software if x.startswith('-')],
            }
            logger.debug('Software diff: %s', data)

            if data['installed']:
                if 'installed' in history:
                    history['installed'].extend(data['installed'])
                else:
                    history['installed'] = data['installed']
            if data['uninstalled']:
                if 'uninstalled' in history:
                    history['uninstalled'].extend(data['uninstalled'])
                else:
                    history['uninstalled'] = data['uninstalled']

            if on_diff:
                on_diff(history)

        if on_stage:
            on_stage(_('Uploading software...'))

        payload = {'id': computer_id, 'inventory': after, 'history': history}

        if api_call is not None:
            response = api_call('upload_software', payload)
        elif self.api is not None:
            response = self.api.upload_software(payload, exit_on_error=False)
        else:
            raise RuntimeError('Neither api_call nor api available for upload_software')

        ret = handle_response(response) if handle_response is not None else response

        if not (isinstance(response, dict) and 'error' in response):
            content = '\n'.join(
                sorted(x.decode('utf-8', errors='replace') if isinstance(x, bytes) else str(x) for x in after)
            )
            utils.write_file(settings.SOFTWARE_FILE, content)

        return ret
