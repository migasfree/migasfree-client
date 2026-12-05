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

import errno
import gettext
import logging
import shutil
import sys

from .. import settings, utils
from ..command import MigasFreeCommand

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeRemoveKeys']

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class MigasFreeRemoveKeys(MigasFreeCommand):
    CMD = 'migasfree remove-keys'

    def run(self, args=None):
        self._check_user_is_root()
        is_all = getattr(args, 'all', False)
        is_debug = getattr(args, 'debug', False)
        is_quiet = getattr(args, 'quiet', True)

        keys_path = settings.KEYS_PATH if is_all else self._get_keys_path()

        if is_debug:
            logger.debug(_('Trying to remove %s directory') % keys_path)

        try:
            shutil.rmtree(keys_path)
        except shutil.Error:
            if not is_quiet:
                self.console.print(_('An error occurred while deleting directory %s') % keys_path)
            sys.exit(errno.EPERM)
        except FileNotFoundError:
            if not is_quiet:
                self.console.print(_('No such directory %s') % keys_path)
            sys.exit(errno.EACCES)

        if not is_quiet:
            self.console.print(_('Directory %s has been removed') % keys_path)

        sys.exit(utils.ALL_OK)
