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
import logging
import os
import socket
import sys
import tempfile

from .. import network, settings, utils

logger = logging.getLogger('migasfree_client')

_LANGUAGE_SUFFIXES = {
    'bash': '.sh',
    'python': '.py',
    'perl': '.pl',
    'php': '.php',
    'ruby': '.rb',
    'cmd': '.cmd',
    'powershell': '.ps1',
}


class CodeEvaluatorService:
    """Service responsible for executing code snippets (traits, attributes, faults)."""

    def __init__(self, is_windows_fn=None, is_linux_fn=None):
        self.is_windows = is_windows_fn or utils.is_windows
        self.is_linux = is_linux_fn or utils.is_linux

    def eval_code(self, name, lang, code):
        """Execute a code snippet in the specified language."""
        code = code.replace('\r', '').strip()  # clean code
        logger.debug('Name: %s', name)
        logger.debug('Language code: %s', lang)

        allowed_languages = ['python', 'perl', 'php', 'ruby']
        if self.is_linux():
            allowed_languages.append('bash')
        if self.is_windows():
            allowed_languages.extend(['cmd', 'powershell'])

        if lang not in allowed_languages:
            return 0, '', ''

        tmp_dir = settings.TMP_PATH
        if tmp_dir and not os.path.isdir(tmp_dir):
            os.makedirs(tmp_dir, mode=0o700, exist_ok=True)
            if self.is_windows() and utils.is_root_user():
                utils.restrict_windows_acl(tmp_dir, is_dir=True, allow_users_read=False)

        suffix = _LANGUAGE_SUFFIXES.get(lang, '')
        fd, filename = tempfile.mkstemp(prefix='mfc_eval_', suffix=suffix, dir=tmp_dir or None)
        os.close(fd)
        try:
            script_body = '\r\n'.join(code.splitlines()) + '\r\n' if lang == 'cmd' and code else code
            if not utils.write_file(filename, script_body, mode=0o600):
                logger.error('Failed to write temporary script for %s', name)
                return 1, '', 'Failed to write temporary script'

            if lang == 'python':
                if getattr(sys, 'frozen', False):
                    cmd = [sys.executable, 'eval', filename]
                else:
                    cmd = [sys.executable or 'python3', filename]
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

            return ret, output, error
        finally:
            with contextlib.suppress(OSError):
                os.remove(filename)

    def eval_attributes(self, computer_id, computer_name, graphic_user, properties):
        """Evaluate attribute properties and return (payload, per_item_results)."""
        user_info = utils.get_user_info(graphic_user)
        payload = {
            'id': computer_id,
            'uuid': utils.get_hardware_uuid(),
            'name': computer_name,
            'fqdn': socket.getfqdn(),
            'ip_address': network.get_network_info().get('ip', ''),
            'sync_user': graphic_user,
            'sync_fullname': user_info.get('fullname', '') if isinstance(user_info, dict) else '',
            'sync_attributes': {},
        }

        results = []
        for item in properties:
            ret, output, error = self.eval_code(item['prefix'], item['language'], item['code'])
            payload['sync_attributes'][item['prefix']] = output
            results.append(
                {
                    'prefix': item['prefix'],
                    'code': item['code'],
                    'ret': ret,
                    'output': output,
                    'error': error,
                }
            )

        return payload, results

    def eval_faults(self, computer_id, fault_definitions):
        """Execute fault checks and return (payload, per_item_results)."""
        payload = {'id': computer_id, 'faults': {}}
        results = []

        for item in fault_definitions:
            ret, result, error = self.eval_code(item['name'], item['language'], item['code'])
            if ret == 0 and result:
                # only send faults with output!
                payload['faults'][item['name']] = result
            results.append(
                {
                    'name': item['name'],
                    'code': item['code'],
                    'ret': ret,
                    'output': result,
                    'error': error,
                }
            )

        return payload, results
