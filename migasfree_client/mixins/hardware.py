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
Hardware collector mixin (delegates to HardwareService).
Maintained for backwards compatibility.
"""

from ..command import require_computer_id
from ..services.hardware import HardwareService
from .renderer import show_stage


class HardwareCollectorMixin:
    """
    Mixin for collecting and uploading hardware inventory.
    Delegates operations to HardwareService.
    """

    @property
    def hardware_service(self):
        if not hasattr(self, '_hardware_service') or self._hardware_service is None:
            self._hardware_service = HardwareService(
                api=getattr(self, 'api', None),
                console=getattr(self, 'console', None),
            )
        else:
            if getattr(self, 'api', None) is not None:
                self._hardware_service.api = self.api
            if getattr(self, 'console', None) is not None:
                self._hardware_service.console = self.console
        return self._hardware_service

    @hardware_service.setter
    def hardware_service(self, value):
        self._hardware_service = value

    @require_computer_id
    def hardware_capture_is_required(self):
        return self.hardware_service.capture_is_required(
            computer_id=self._computer_id,
            on_failed=self.operation_failed if hasattr(self, 'operation_failed') else None,
        )

    @require_computer_id
    def update_hardware_inventory(self):
        return self.hardware_service.update_inventory(
            computer_id=self._computer_id,
            on_stage=lambda msg: show_stage(self, msg, stage='hardware'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_error=self._report_error if hasattr(self, '_report_error') else None,
        )
