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
Console and UI rendering service.
"""

import gettext
import json
import logging
import os
import sys
import time

from rich.console import Console

from .. import settings, utils

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')

_STAGE_PERCENTAGES = {
    'connection': 5,
    'attributes': 10,
    'faults': 20,
    'repositories': 30,
    'metadata': 40,
    'uninstall': 50,
    'install': 65,
    'update': 75,
    'software': 85,
    'hardware': 90,
    'finish': 100,
}


class ConsoleRenderer:
    """Service responsible for console, progress, and error rendering."""

    def __init__(self, console=None, error_console=None, error_file=None, json_mode=False):
        self.console = console or Console(log_path=False)
        self.error_console = error_console or Console(
            stderr=True, log_path=False, style='bright_red', force_terminal=True
        )
        self.error_file = error_file or os.path.join(settings.TMP_PATH, 'migasfree.err')
        self.json_mode = json_mode
        self._sync_stage = 'sync'
        self._sync_progress = 0

    def show_stage(self, msg, stage=None):
        self.show_message(msg, stage=stage)

    def show_message(self, msg, stage=None):
        if self.json_mode:
            if stage is None:
                stage = self._sync_stage
                percent = self._sync_progress
            else:
                percent = _STAGE_PERCENTAGES.get(stage, self._sync_progress)
                self._sync_stage = stage

            self._sync_progress = percent

            payload = {'type': 'progress', 'stage': stage, 'percent': percent, 'detail': msg, 'message': msg}
            sys.stdout.write(json.dumps(payload) + '\n')
            sys.stdout.flush()
        else:
            self.console.print()
            self.console.print('[bright_black]' + '⎯' * 76 + '[/bright_black]')
            self.console.print(f'[bold blue]➔[/bold blue] [bold]{msg}[/bold]\n')

    def show_config_options(self, config_options, config_file=None):
        if self.json_mode:
            return

        conf_file = config_file or (settings.CONF_FILE if os.path.isfile(settings.CONF_FILE) else '')
        self.console.print()
        self.console.print(_('Config options: %s') % conf_file)

        for item in config_options:
            label = item[0]
            value = item[1]
            env_var = item[2] if len(item) > 2 else None
            file_key = item[3] if len(item) > 3 else None
            show = item[4] if len(item) > 4 else True
            raw_config = item[5] if len(item) > 5 else {}

            if show:
                indicator = ''
                if env_var and env_var in os.environ:
                    indicator = _('(ENV)')
                elif file_key and file_key in raw_config:
                    indicator = _('(FILE)')
                else:
                    indicator = _('(DEFAULT)')

                if indicator:
                    self.console.print(f'\t{label}: {value} {indicator}')
                else:
                    self.console.print(f'\t{label}: {value}')

    def show_running_options(self, server_version, ssl_cert, pms=None, architecture=None):
        if self.json_mode:
            return

        self.console.print()
        self.console.print(_('Running options:'))
        self.console.print(f'\t{_("migasfree server version")}: {server_version or _("None")}')
        self.console.print(f'\t{_("SSL certificate")}: {ssl_cert}')
        if ssl_cert is not None and not isinstance(ssl_cert, bool) and not os.path.exists(ssl_cert):
            self.console.print(
                f'\t\t{_("Warning")}: {_("Certificate does not exist and authentication is not guaranteed")}'
            )
        self.console.print(f'\t{_("PMS")}: {pms}')
        if pms and architecture:
            self.console.print(f'\t{_("Architecture")}: {architecture}')

    def write_error(self, msg, append=False):
        if not self.error_file:
            return

        mode = 'ab' if append or os.path.isfile(self.error_file) else 'wb'
        text = '{}\n{}\n{}\n\n'.format('-' * 20, time.strftime('%Y-%m-%d %H:%M:%S'), str(msg))
        text_bytes = bytes(text, encoding='utf8')

        try:
            with open(self.error_file, mode) as f:
                f.write(text_bytes)
        except OSError as e:
            logger.error('Failed to write to error file %s: %s', self.error_file, e)

    def operation_ok(self, info=''):
        if self.json_mode:
            msg = str(info) if info else _('Ok')
            payload = {'type': 'status', 'stage': 'ok', 'message': msg}
            sys.stdout.write(json.dumps(payload) + '\n')
            sys.stdout.flush()
        else:
            msg = str(info) if info else _('Ok')
            self.console.print(rf'[bold green]✓ \[OK] {msg}[/bold green]')

    def operation_failed(self, info=''):
        if self.json_mode:
            payload = {'type': 'status', 'stage': 'failed', 'message': str(info)}
            sys.stdout.write(json.dumps(payload) + '\n')
            sys.stdout.flush()
        else:
            msg = str(info) if info else _('Failed')
            target_console = self.console if utils.is_windows() else self.error_console
            target_console.print(rf'[bold red]✗ \[ERROR] {msg}[/bold red]')

    def report_error(self, msg):
        self.operation_failed(msg)
        logger.error(msg)
        self.write_error(msg)
