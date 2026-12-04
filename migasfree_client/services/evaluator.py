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
Code evaluation service for server-provided attributes and faults.
"""

import contextlib
import gettext
import logging
import os
import socket
import sys
import tempfile

from .. import network, utils

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class CodeEvaluatorService:
    """Service responsible for executing code snippets (traits, attributes, faults)."""

    def __init__(self, console=None, is_windows_fn=None, is_linux_fn=None):
        self.console = console
        self.is_windows = is_windows_fn or utils.is_windows
        self.is_linux = is_linux_fn or utils.is_linux

    def _status_context(self):
        if self.console and hasattr(self.console, 'status'):
            return self.console.status('')

        @contextlib.contextmanager
        def _dummy():
            yield

        return _dummy()

    def eval_code(self, name, lang, code, on_error=None):
        """Execute a code snippet in the specified language."""
        code = code.replace('\r', '').strip()  # clean code
        logger.debug('Name: %s', name)
        logger.debug('Language code: %s', lang)
        logger.debug('Code: %s', code)

        fd, filename = tempfile.mkstemp()
        os.close(fd)
        try:
            utils.write_file(filename, code)

            allowed_languages = ['python', 'perl', 'php', 'ruby']
            if self.is_linux():
                allowed_languages.append('bash')
            if self.is_windows():
                allowed_languages.extend(['cmd', 'powershell'])

            if lang not in allowed_languages:
                return 0, '', ''

            if lang == 'python':
                if self.is_windows():
                    if getattr(sys, 'frozen', False):
                        cmd = [sys.executable, 'eval', filename]
                    else:
                        cmd = [sys.executable, filename]
                else:
                    cmd = ['python3', filename]
            elif lang == 'cmd' and self.is_windows():
                cmd = ['cmd', '/c', filename]
            elif lang == 'powershell' and self.is_windows():
                cmd = ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', filename]
            else:
                cmd = [lang, filename]

            ret, output, error = utils.timeout_execute(cmd)
            logger.debug('Executed command: %s', cmd)
            logger.debug('Output: %s', output)
            if ret != 0:
                logger.error('Error: %s', error)
                msg = _('Name: "%s"\n') % name
                msg += _('Code "%s" with error: %s') % (code, error)
                if on_error:
                    on_error(msg)

            return ret, output, error
        finally:
            with contextlib.suppress(OSError):
                os.remove(filename)

    def eval_attributes(
        self,
        computer_id,
        computer_name,
        graphic_user,
        properties,
        on_stage=None,
        on_ok=None,
        on_failed=None,
        on_error=None,
        eval_code_fn=None,
    ):
        """Evaluate attribute properties and compile report."""
        eval_fn = eval_code_fn or self.eval_code
        user_info = utils.get_user_info(graphic_user)
        response = {
            'id': computer_id,
            'uuid': utils.get_hardware_uuid(),
            'name': computer_name,
            'fqdn': socket.getfqdn(),
            'ip_address': network.get_network_info().get('ip', ''),
            'sync_user': graphic_user,
            'sync_fullname': user_info.get('fullname', '') if isinstance(user_info, dict) else '',
            'sync_attributes': {},
        }

        if on_stage:
            on_stage(_('Evaluating attributes...'))

        with self._status_context():
            for item in properties:
                try:
                    ret, output, error = eval_fn(item['prefix'], item['language'], item['code'], on_error=on_error)
                except TypeError:
                    ret, output, error = eval_fn(item['prefix'], item['language'], item['code'])
                response['sync_attributes'][item['prefix']] = output
                info = f'{item["prefix"]}: {output}'
                if ret == 0 and output.strip() != '':
                    if on_ok:
                        on_ok(info)
                else:
                    if error:
                        info = f'{item["prefix"]}: {error}'
                        if on_failed:
                            on_failed(info)
                        if on_error:
                            on_error(_('Error: property %s without value') % item['prefix'])

        return response

    def eval_faults(
        self,
        computer_id,
        fault_definitions,
        on_stage=None,
        on_ok=None,
        on_failed=None,
        eval_code_fn=None,
    ):
        """Execute fault checks and compile active faults."""
        eval_fn = eval_code_fn or self.eval_code
        response = {'id': computer_id, 'faults': {}}

        if on_stage:
            on_stage(_('Executing faults...'))

        with self._status_context():
            for item in fault_definitions:
                ret, result, error = eval_fn(item['name'], item['language'], item['code'])
                info = f'{item["name"]}: {result}'
                if ret == 0:
                    if result:
                        # only send faults with output!
                        response['faults'][item['name']] = result
                        if on_failed:
                            on_failed(info)
                    else:
                        if on_ok:
                            on_ok(info)
                else:
                    if on_failed:
                        on_failed(f'{item["name"]}: {error}')

        return response
