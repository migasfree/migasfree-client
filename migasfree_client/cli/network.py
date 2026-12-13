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

import gettext
import json
import sys

from .. import utils
from ..command import MigasFreeCommand
from ..network import get_network_info

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeNetwork']

_ = gettext.gettext


class MigasFreeNetwork(MigasFreeCommand):
    CMD = 'migasfree network'

    def run(self, args=None):
        super().run(args, init_command=False, show_config=False)
        net_info = get_network_info()

        if self._json:
            ret = {
                'network': net_info.get('net', ''),
                'mask': net_info.get('netmask', ''),
                'ip_address': net_info.get('ip', ''),
            }
            self.console.print(json.dumps(ret), soft_wrap=True, markup=False)
        elif not self._quiet:
            self.console.print(_('Network Configuration:'))
            self.console.print(f'  {_("IP Address")}: {net_info.get("ip", "")}')
            self.console.print(f'  {_("Netmask")}:    {net_info.get("netmask", "")}')
            self.console.print(f'  {_("Network")}:    {net_info.get("net", "")}')

        sys.exit(utils.ALL_OK)
