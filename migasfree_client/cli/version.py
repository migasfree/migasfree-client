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

import sys

from .. import utils
from ..command import MigasFreeCommand

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeVersion']


class MigasFreeVersion(MigasFreeCommand):
    CMD = 'migasfree version'

    def run(self, args=None):
        super().run(args, init_command=False, show_config=False)
        if self._quiet:
            self.console.print(utils.get_mfc_release())
        else:
            self._show_config_options()

        sys.exit(utils.ALL_OK)
