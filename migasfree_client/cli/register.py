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

import contextlib
import errno
import getpass
import gettext
import logging
import sys

from .. import settings, utils
from ..command import MigasFreeCommand, lock_file_context

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeRegister']

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class MigasFreeRegister(MigasFreeCommand):
    CMD = 'migasfree register'

    def register_computer(self, user=None, pwd=None, assume_yes=False):
        if not assume_yes:
            carry_on = utils.query_yes_no(_('Have you check config options in this machine (%s)?') % settings.CONF_FILE)
            if carry_on == 'no':
                msg = _('Check %s file and register again') % settings.CONF_FILE
                self.operation_failed(msg)
                sys.exit(errno.EAGAIN)

        if not self._auto_register():
            if (not user or not pwd) and utils.is_linux():
                with contextlib.suppress(Exception):
                    sys.stdin = open('/dev/tty')  # noqa: SIM115

            if not user:
                user = input('{}: '.format(_('User to register computer at server')))

            if not user:
                self.operation_failed(_('Empty user. Exiting %s.') % self.CMD)
                logger.info('Empty user in register computer option')
                sys.exit(errno.EAGAIN)

            if not pwd:
                pwd = getpass.getpass('{}: '.format(_('Password')))

            self._show_message(_('Registering computer...'))
            if not self._save_sign_keys(user, pwd):
                sys.exit(errno.EPERM)
            if not self._save_computer(user, pwd):
                sys.exit(errno.ENODATA)

        self.operation_ok(_('Computer registered at server'))

        self._show_message(_('Fetching mTLS certificates...'))
        self._fetch_mtls_certificates(username=user, password=pwd)

    def run(self, args=None):
        self._check_user_is_root()
        super().run(args)

        pwd = self._resolve_password(args)
        with lock_file_context(self.CMD, self.LOCK_FILE):
            self.register_computer(args.user, pwd, getattr(args, 'assume_yes', False))
