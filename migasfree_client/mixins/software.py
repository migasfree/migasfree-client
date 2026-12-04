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
Software manager mixin (delegates to SoftwareService).
Maintained for backwards compatibility.
"""

import gettext
import logging

from ..command import require_computer_id
from ..services.software import SoftwareService
from .renderer import show_stage

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class SoftwareManagerMixin:
    """
    Mixin for managing software operations via the appropriate PMS.
    Delegates operations to SoftwareService.
    """

    @property
    def software_service(self):
        if not hasattr(self, '_software_service') or self._software_service is None:
            self._software_service = SoftwareService(
                pms=getattr(self, 'pms', None),
                api=getattr(self, 'api', None),
                console=getattr(self, 'console', None),
            )
        else:
            if getattr(self, 'pms', None) is not None:
                self._software_service.pms = self.pms
            if getattr(self, 'api', None) is not None:
                self._software_service.api = self.api
            if getattr(self, 'console', None) is not None:
                self._software_service.console = self.console
        return self._software_service

    @software_service.setter
    def software_service(self, value):
        self._software_service = value

    @staticmethod
    def software_history(software):
        return SoftwareService.software_history(software)

    def create_repositories(self):
        self._check_pms()

        repos = self.get_repositories()

        server = self.migas_server
        if self.migas_package_proxy_cache:
            server = f'{self.migas_package_proxy_cache}/{server}'

        ret = self.software_service.create_repositories(
            protocol=self.migas_protocol,
            server=server,
            repositories=repos,
            on_stage=lambda msg: show_stage(self, msg, stage='repositories'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_error=lambda msg: (
                setattr(self, '_pms_status_ok', False),
                self._report_error(msg) if hasattr(self, '_report_error') else None,
            ),
        )
        return ret

    def clean_pms_cache(self):
        """clean cache of Package Management System"""
        self._check_pms()

        ret = self.software_service.clean_pms_cache(
            on_stage=lambda msg: show_stage(self, msg, stage='metadata'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_error=self._report_error if hasattr(self, '_report_error') else None,
        )
        return ret

    def uninstall_packages(self, packages):
        self._check_pms()

        ret, _error = self.software_service.uninstall_packages(
            packages=packages,
            on_stage=lambda msg: show_stage(self, msg, stage='uninstall'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_error=lambda msg: (
                setattr(self, '_pms_status_ok', False),
                self._report_error(msg) if hasattr(self, '_report_error') else None,
            ),
        )
        return ret

    def install_mandatory_packages(self, packages):
        self._check_pms()

        ret, _error = self.software_service.install_mandatory_packages(
            packages=packages,
            on_stage=lambda msg: show_stage(self, msg, stage='install'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_error=lambda msg: (
                setattr(self, '_pms_status_ok', False),
                self._report_error(msg) if hasattr(self, '_report_error') else None,
            ),
        )
        return ret

    def _update_packages(self):
        self._check_pms()

        ret, _error = self.software_service.update_packages(
            on_stage=lambda msg: show_stage(self, msg, stage='update'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_error=lambda msg: (
                setattr(self, '_pms_status_ok', False),
                self._report_error(msg) if hasattr(self, '_report_error') else None,
            ),
        )
        return ret

    def mandatory_pkgs(self):
        response = self.get_mandatory_packages()
        if not response:
            return

        if 'remove' in response:
            self.uninstall_packages(response['remove'])
        if 'install' in response:
            self.install_mandatory_packages(response['install'])

    @require_computer_id
    def upload_software(self, before, history):
        self._check_pms()

        def on_diff(diff_history):
            if hasattr(self, '_show_message'):
                self._show_message(_('Software diff'))
            if hasattr(self, 'console'):
                self.console.print(diff_history)

        return self.software_service.upload_software(
            computer_id=self._computer_id,
            before=before,
            history=history,
            on_stage=lambda msg: show_stage(self, msg, stage='software'),
            on_diff=on_diff,
            api_call=self._api_call if hasattr(self, '_api_call') else None,
            handle_response=self._handle_response if hasattr(self, '_handle_response') else None,
        )
