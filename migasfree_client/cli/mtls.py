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
import sys

from .. import mtls, utils
from ..command import MigasFreeCommand

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeImportMtls']

_ = gettext.gettext


class MigasFreeImportMtls(MigasFreeCommand):
    CMD = 'migasfree import-mtls'

    def run(self, args=None):
        super().run(args, init_command=False, show_config=False)
        self._check_user_is_root()
        self._show_message(_('Importing mTLS certificate...'))

        target_server = getattr(args, 'server', None) or self.migas_server
        result = mtls.import_mtls_certificate(args.cert_file, target_server)

        if result['success']:
            self.operation_ok(result['message'])
            sys.exit(utils.ALL_OK)
        else:
            self.operation_failed(result['message'])
            sys.exit(errno.EPERM)
