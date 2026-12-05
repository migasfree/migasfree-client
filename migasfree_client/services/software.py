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

import logging
import os

from .. import settings, utils

logger = logging.getLogger('migasfree_client')


class SoftwareService:
    """Service responsible for PMS package operations and inventory synchronization."""

    def __init__(self, pms=None, api=None):
        self.pms = pms
        self.api = api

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

    def create_repositories(self, protocol, server, repositories):
        """Configure repositories via PMS."""
        return self.pms.create_repos(protocol, server, repositories)

    def clean_pms_cache(self):
        """Clean package management system cache."""
        return self.pms.clean_all()

    def uninstall_packages(self, packages):
        """Uninstall specified packages silently."""
        return self.pms.remove_silent(packages)

    def install_mandatory_packages(self, packages):
        """Install mandatory packages silently."""
        return self.pms.install_silent(packages)

    def update_packages(self):
        """Update system packages silently."""
        return self.pms.update_silent()

    def compute_diff(self, before, history):
        """Query current packages, update history with diff, and return (after, history, has_diff)."""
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

        return after, history, bool(diff_software)

    def upload_software(self, computer_id, inventory, history, api=None):
        """Upload software inventory and history to the server and persist snapshot."""
        payload = {'id': computer_id, 'inventory': inventory, 'history': history}

        api_client = api or self.api
        if api_client is None:
            raise RuntimeError('API client not available for upload_software')

        response = api_client.upload_software(payload, exit_on_error=False)

        if not (isinstance(response, dict) and 'error' in response):
            content = '\n'.join(
                sorted(x.decode('utf-8', errors='replace') if isinstance(x, bytes) else str(x) for x in inventory)
            )
            utils.write_file(settings.SOFTWARE_FILE, content)

        return response
