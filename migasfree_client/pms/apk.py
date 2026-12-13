# Copyright (c) 2025-2026 Jose Antonio Chavarría <jachavar@gmail.com>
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

import logging
import os
import re

from ..utils import ALL_OK, execute, read_file, sanitize_path, write_file, write_file_if_changed
from .pms import Pms, invalidate_installed_cache

__author__ = 'Jose Antonio Chavarría'
__license__ = 'GPLv3'

logger = logging.getLogger('migasfree_client')

_APK_NV_RE = re.compile(r'^(.+)-([0-9][^-]*-r[0-9]+)$')
_APK_NV_FALLBACK_RE = re.compile(r'^(.+)-([0-9][^-]*)$')


@Pms.register('Apk')
class Apk(Pms):
    """
    PMS for APK based systems (Alpine Linux)
    """

    def __init__(self):
        super().__init__()

        self._name = 'apk'
        self._pms = '/sbin/apk'
        self._repo = '/etc/apk/repositories'
        self._mimetype = [
            'application/x-alpine-package',
            'application/vnd.alpine.package',
            'application/vnd.alpine.apk',
        ]
        self._extensions = ['apk']

    @invalidate_installed_cache
    def install(self, package):
        """
        bool install(string package)
        """

        cmd = [self._pms, 'add', *self._normalize_packages(package)]
        logger.debug(' '.join(cmd))

        return execute(cmd)[0] == ALL_OK

    @invalidate_installed_cache
    def remove(self, package):
        """
        bool remove(string package)
        """

        cmd = [self._pms, 'del', *self._normalize_packages(package)]
        logger.debug(' '.join(cmd))

        return execute(cmd)[0] == ALL_OK

    def search(self, pattern):
        """
        bool search(string pattern)
        """

        cmd = [self._pms, 'search', pattern.strip()]
        logger.debug(' '.join(cmd))

        return execute(cmd)[0] == ALL_OK

    @invalidate_installed_cache
    def update_silent(self):
        """
        (bool, string) update_silent(void)
        """

        cmd = [self._pms, 'update']
        logger.debug(' '.join(cmd))

        _ret, _, _error = execute(cmd, interactive=False, verbose=True)

        if _ret == ALL_OK:
            cmd = [self._pms, 'upgrade']
            logger.debug(' '.join(cmd))
            _ret, _, _error_upgrade = execute(cmd, interactive=False, verbose=True)
            if _error_upgrade:
                _error = f'{_error}\n{_error_upgrade}' if _error else _error_upgrade

        return _ret == ALL_OK, _error

    @invalidate_installed_cache
    def _execute_silent(self, action, package_set):
        """
        (bool, string) _execute_silent(string action, list package_set)
        Common logic for install_silent and remove_silent
        """

        if not isinstance(package_set, list):
            return False, f'package_set is not a list: {package_set}'

        installed = self._get_installed_packages()

        if action == 'add':
            package_set = [pkg.strip() for pkg in package_set if pkg.strip() not in installed]
        elif action == 'del':
            package_set = [pkg.strip() for pkg in package_set if pkg.strip() in installed]

        if not package_set:
            return True, None

        cmd = [self._pms, action, *package_set]
        logger.debug(' '.join(cmd))

        _ret, _, _error = execute(cmd, interactive=False, verbose=True)

        return _ret == ALL_OK, _error

    def install_silent(self, package_set):
        """
        (bool, string) install_silent(list package_set)
        """

        return self._execute_silent('add', package_set)

    def remove_silent(self, package_set):
        """
        (bool, string) remove_silent(list package_set)
        """

        return self._execute_silent('del', package_set)

    @staticmethod
    def _split_apk_name_version(entry):
        match = _APK_NV_RE.match(entry) or _APK_NV_FALLBACK_RE.match(entry)
        if match:
            return match.group(1), match.group(2)
        return entry, ''

    @invalidate_installed_cache
    def clean_all(self):
        """
        bool clean_all(void)
        """

        cmd = [self._pms, 'cache', 'clean']
        logger.debug(' '.join(cmd))

        return execute(cmd, interactive=False)[0] == ALL_OK

    def query_all(self):
        """
        ordered list query_all(void)
        list format: name_version_architecture.extension
        """

        cmd = [self._pms, 'info', '-v']
        logger.debug(' '.join(cmd))

        _ret, _packages, _ = execute(cmd, interactive=False)
        if _ret != ALL_OK or not _packages:
            return []

        arch = self.get_system_architecture()

        _result = []
        for raw_line in _packages.strip().splitlines():
            line = raw_line.strip()
            if not line:
                continue
            name, version = self._split_apk_name_version(line)
            if version:
                _result.append(f'{name}_{version}_{arch}.apk')
            else:
                _result.append(f'{name}_{arch}.apk')

        return sorted(_result)

    _BEGIN_MARKER = '# BEGIN migasfree repositories'
    _END_MARKER = '# END migasfree repositories'

    def create_repos(self, protocol, server, repositories):
        """
        bool create_repos(string protocol, string server, list repositories)
        """

        current_lines = []
        if os.path.exists(self._repo):
            try:
                with open(self._repo, encoding='utf-8') as f:
                    current_lines = f.read().splitlines()
            except OSError:
                return False

        desired_lines = []
        for repo in repositories:
            template = repo.get('source_template', '')
            if not template:
                continue
            formatted = template.format(protocol=protocol, server=server)
            for item in formatted.splitlines():
                stripped = item.strip()
                if stripped and stripped not in desired_lines:
                    desired_lines.append(stripped)

        desired_set = set(desired_lines)
        preserved_lines = []
        in_migasfree_block = False
        for line in current_lines:
            stripped = line.strip()
            if stripped == self._BEGIN_MARKER:
                in_migasfree_block = True
                continue
            if stripped == self._END_MARKER:
                in_migasfree_block = False
                continue
            if in_migasfree_block or stripped in desired_set:
                continue
            preserved_lines.append(line)

        while preserved_lines and not preserved_lines[-1].strip():
            preserved_lines.pop()

        if desired_lines:
            if preserved_lines:
                preserved_lines.append('')
            preserved_lines.append(self._BEGIN_MARKER)
            preserved_lines.extend(desired_lines)
            preserved_lines.append(self._END_MARKER)

        new_content = '\n'.join(preserved_lines) + ('\n' if preserved_lines else '')
        return write_file_if_changed(self._repo, new_content)

    @invalidate_installed_cache
    def import_server_key(self, file_key, server=None):
        """
        bool import_server_key(string file_key, string server=None)
        """

        key_name = f'{sanitize_path(server.rsplit("/", 1)[-1])}.rsa.pub' if server else os.path.basename(file_key)
        key_target = os.path.join('/etc/apk/keys', key_name)
        key_data = read_file(file_key)
        if not key_data:
            return False

        return write_file(key_target, key_data, mode=0o644)

    def get_system_architecture(self):
        """
        string get_system_architecture(void)
        """

        cmd = [self._pms, '--print-arch']
        logger.debug(' '.join(cmd))

        _ret, _arch, _ = execute(cmd, interactive=False)

        return _arch.strip() if _ret == ALL_OK else ''

    def available_packages(self):
        """
        list available_packages(void)
        """

        cmd = [self._pms, 'search', '-q']
        logger.debug(' '.join(cmd))

        _ret, _output, _error = execute(cmd, interactive=False)

        return sorted(_output.strip().splitlines()) if _ret == ALL_OK else []
