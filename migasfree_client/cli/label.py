# Copyright (c) 2015-2026 Jose Antonio Chavarría <jachavar@gmail.com>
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
import logging
import sys

from rich.panel import Panel

from ..command import MigasFreeCommand, require_computer_id, require_sign_keys
from ..utils import ALL_OK

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeLabel']

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class MigasFreeLabel(MigasFreeCommand):
    def __init__(self):
        super().__init__()

    @require_sign_keys
    @require_computer_id
    def get_label(self):
        logger.debug('Getting label')
        response = self.api.get_label(self._computer_id)
        return self._handle_response(response, success_msg=False)

    def _show_console_label(self, info):
        project_label = _('PROJECT/LABEL:')
        uuid_label = _('UUID:')
        server_label = _('SERVER:')
        helpdesk_label = _('HELPDESK:')
        panel_title = _('MIGASFREE LABEL')
        server_url = f'{self.migas_protocol}://{self.migas_server}'
        if getattr(self, 'migas_port', ''):
            server_url = f'{server_url}:{self.migas_port}'

        card_content = (
            f'[bold cyan]{project_label}[/bold cyan] {info.get("search")}\n'
            f'[bold cyan]{uuid_label}[/bold cyan]          {info.get("uuid")}\n'
            f'[bold cyan]{server_label}[/bold cyan]        {server_url}\n'
            f'[bold cyan]{helpdesk_label}[/bold cyan]      {info.get("helpdesk")}'
        )

        self.console.print()
        self.console.print(
            Panel(
                card_content,
                title=f'[bold green]{panel_title}[/bold green]',
                title_align='center',
                border_style='green',
                width=60,
            )
        )

    def _show_label(self):
        info = self.get_label()
        self._show_console_label(info)

    def run(self, args=None):
        super().run(args)

        if getattr(args, 'json', False):
            info = self.get_label()
            self.console.print(json.dumps(info), soft_wrap=True, markup=False)
        else:
            self._show_label()

        self.end_of_transmission()

        sys.exit(ALL_OK)
