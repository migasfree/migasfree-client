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
import json
import logging
import os
import re
import sys
from urllib.parse import urlparse

from .. import settings, utils
from ..command import MigasFreeCommand
from ..mtls import get_mtls_ca_file

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class MigasFreeConf(MigasFreeCommand):
    CMD = 'migasfree conf'

    def run(self, args=None):
        super().run(args, init_command=False, show_config=False)

        if args is None:
            return

        # Determine if we are writing or just reading
        write_operations = {
            'Server': args.server,
            'Project': args.project,
            'Auto_Update_Packages': args.auto_update_packages,
            'Manage_Devices': args.manage_devices,
            'Upload_Hardware': args.upload_hardware,
            'Computer_Name': args.computer_name,
            'Debug': args.debug_mode,
            'Package_Proxy_Cache': args.package_proxy_cache,
            'Proxy': args.proxy,
            'Verify_Hostname': getattr(args, 'verify_hostname', None),
        }

        # Filter out None values
        to_write = {k: v for k, v in write_operations.items() if v is not None}

        if not to_write:
            if getattr(args, 'json', False):
                server_display = (
                    f'{self.migas_server}:{self.migas_port}' if getattr(self, 'migas_port', '') else self.migas_server
                )
                ret = {
                    'server': server_display,
                    'project': self.migas_project,
                    'computer_name': self.migas_computer_name,
                    'user': utils.get_graphic_user(None),
                    'uuid': utils.get_hardware_uuid(),
                    'api_protocol': self.api_protocol(),
                    'manage_devices': self.migas_manage_devices,
                    'verify_hostname': getattr(self, 'migas_verify_hostname', True),
                    'ca_file': get_mtls_ca_file(self.migas_server),
                }
                self.console.print(json.dumps(ret, ensure_ascii=False), soft_wrap=True, markup=False)
            else:
                self._show_config_options()
            return

        self._check_user_is_root()

        # Validate values before writing
        for key, value in to_write.items():
            if not self._validate_value(key, value):
                logger.error(_('Invalid value for %s: %s'), key, value)
                sys.exit(errno.EINVAL)

        # Write to file
        for key, value in to_write.items():
            self._set_config_value(settings.CONF_FILE, 'client', key, value)
            self._show_message(_('Set %s = %s') % (key, value))

    def _validate_value(self, key, value):
        if key == 'Server':
            if not value:
                return False
            # Check scheme
            if '://' not in value:
                value = 'https://' + value
            parsed = urlparse(value)
            return not (parsed.scheme not in ('http', 'https') or not parsed.hostname)

        elif key == 'Project':
            if not value:
                return False
            return bool(re.match(r'^[\w.-]+$', value))

        elif key == 'Computer_Name':
            if not value:
                return True
            # RFC 1123 loosely
            return bool(re.match(r'^[\w.-]+$', value))

        elif key in ('Package_Proxy_Cache', 'Proxy'):
            if not value:
                return True  # Empty to disable
            match = re.match(r'^(?:https?://)?([^:/\s]+):(\d+)/?$', value)
            if not match:
                return False
            port = int(match.group(2))
            return 1 <= port <= 65535

        return True

    def _set_config_value(self, conf_file, section, key, value):
        """Update a specific configuration value in an ini file preserving comments."""
        if not os.path.isfile(conf_file):
            if value == '':
                return
            utils.write_file(conf_file, f'[{section}]\n{key} = {value}\n')
            return

        with open(conf_file, encoding='utf-8') as fh:
            content = fh.read()

        lines = content.splitlines(keepends=True)
        section_header_pat = re.compile(r'^[ \t]*\[([^\]]+)\][ \t]*(?:\r?\n)?$')
        target_section = section.lower()

        section_start = None
        section_end = len(lines)
        for idx, line in enumerate(lines):
            header_match = section_header_pat.match(line)
            if header_match:
                if section_start is not None:
                    section_end = idx
                    break
                if header_match.group(1).strip().lower() == target_section:
                    section_start = idx

        active_pat = re.compile(
            r'^((?![ \t]*#)[ \t]*' + re.escape(key) + r'[ \t]*=[ \t]*)(.*?)(\r?\n)?$',
            re.IGNORECASE,
        )
        comment_pat = re.compile(
            r'^([ \t]*#[ \t]*' + re.escape(key) + r'[ \t]*=.*?)(\r?\n)?$',
            re.IGNORECASE,
        )

        if value == '':
            if section_start is None:
                return
            for idx in range(section_start + 1, section_end):
                match = active_pat.match(lines[idx])
                if match:
                    newline = match.group(3) or ''
                    lines[idx] = f'# {match.group(1)}{match.group(2)}{newline}'
                    utils.write_file(conf_file, ''.join(lines))
                    return
            return

        if str(value).lower() == 'true':
            value = 'True'
        elif str(value).lower() == 'false':
            value = 'False'

        if section_start is not None:
            for idx in range(section_start + 1, section_end):
                match = active_pat.match(lines[idx])
                if match:
                    newline = match.group(3) or ''
                    lines[idx] = f'{match.group(1)}{value}{newline}'
                    utils.write_file(conf_file, ''.join(lines))
                    return

            for idx in range(section_start + 1, section_end):
                match = comment_pat.match(lines[idx])
                if match:
                    newline = match.group(2) or '\n'
                    if not match.group(2):
                        lines[idx] = f'{match.group(1)}{newline}'
                    lines.insert(idx + 1, f'{key} = {value}{newline}')
                    utils.write_file(conf_file, ''.join(lines))
                    return

            if not lines[section_start].endswith(('\n', '\r')):
                lines[section_start] += '\n'
            lines.insert(section_start + 1, f'{key} = {value}\n')
            utils.write_file(conf_file, ''.join(lines))
            return

        prefix = '' if (not content or content.endswith(('\n', '\r'))) else '\n'
        new_content = f'{content}{prefix}\n[{section}]\n{key} = {value}\n'
        utils.write_file(conf_file, new_content)
