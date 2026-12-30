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
import os
import sys

from .. import utils
from ..command import MigasFreeCommand

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeSession']

_ = gettext.gettext


def _get_session_info():
    graphic_pid, _graphic_process = utils.get_graphic_pid()
    if not graphic_pid:
        user = os.environ.get('USER') or os.environ.get('USERNAME') or ''
        display = ''
    else:
        user = utils.get_graphic_user(graphic_pid) or ''
        display = utils.get_user_display_graphic(graphic_pid)

    user_info = utils.get_user_info(user)
    info = user_info if isinstance(user_info, dict) else {}

    return {
        'user': user,
        'fullname': info.get('fullname', ''),
        'uid': info.get('uid', ''),
        'gid': info.get('gid', ''),
        'home': info.get('home', ''),
        'shell': info.get('shell', ''),
        'display': display,
    }


class MigasFreeSession(MigasFreeCommand):
    CMD = 'migasfree session'

    def run(self, args=None):
        super().run(args, init_command=False, show_config=False)
        session_info = _get_session_info()

        if self._json:
            self.console.print(json.dumps(session_info, ensure_ascii=False), soft_wrap=True, markup=False)
        elif not self._quiet:
            self.console.print(_('Session Information:'))
            self.console.print(f'  {_("User")}:     {session_info["user"]}')
            self.console.print(f'  {_("Fullname")}: {session_info["fullname"]}')
            self.console.print(f'  {_("UID")}:      {session_info["uid"]}')
            self.console.print(f'  {_("GID")}:      {session_info["gid"]}')
            self.console.print(f'  {_("Home")}:     {session_info["home"]}')
            self.console.print(f'  {_("Shell")}:    {session_info["shell"]}')
            self.console.print(f'  {_("Display")}:  {session_info["display"]}')

        sys.exit(utils.ALL_OK)
