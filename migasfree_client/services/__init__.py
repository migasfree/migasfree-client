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
Standalone domain services for migasfree-client.
Decouples core business logic from CLI inheritance and mixins.
"""

from .evaluator import CodeEvaluatorService
from .hardware import (
    HardwareCaptureError,
    HardwareParseError,
    HardwareService,
    HardwareServiceError,
    HardwareUploadError,
)
from .renderer import ConsoleRenderer
from .software import SoftwareService

__all__ = [
    'CodeEvaluatorService',
    'ConsoleRenderer',
    'HardwareCaptureError',
    'HardwareParseError',
    'HardwareService',
    'HardwareServiceError',
    'HardwareUploadError',
    'SoftwareService',
]
