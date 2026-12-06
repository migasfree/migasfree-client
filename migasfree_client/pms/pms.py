# Copyright (c) 2011-2026 Jose Antonio Chavarría <jachavar@gmail.com>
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

import re

__author__ = 'Jose Antonio Chavarría'
__license__ = 'GPLv3'

_VERSION_SEP_RE = re.compile(r'^\d+[.:+-]')
_DIGIT_START_RE = re.compile(r'^\d')


def invalidate_installed_cache(func):
    """
    Decorator to invalidate the installed packages cache if the method is successful.
    """

    def wrapper(self, *args, **kwargs):
        res = func(self, *args, **kwargs)
        # If returns (bool, str) or just bool, check the success
        success = res[0] if isinstance(res, tuple) else res
        if success:
            self._installed_cache = None
        return res

    return wrapper


class Pms:
    """
    PMS: Package Management System
    Interface class
    Abstract methods
    """

    # http://stackoverflow.com/questions/3786762/dynamic-base-class-and-factories
    _entity_ = None
    _entities_ = {}  # noqa: RUF012

    @classmethod
    def factory(cls, entity):
        return cls._entities_[entity]

    @classmethod
    def register(cls, entity):
        def decorator(subclass):
            cls._entities_[entity] = subclass
            subclass._entity_ = entity
            return subclass

        return decorator

    def __init__(self):
        self._installed_cache = None
        self._name = ''  # Package Management System name
        self._pm = ''  # Package Manager command
        self._pms = ''  # Package Management System command
        self._repo = ''  # Repositories file
        self._mimetype = []  # Allowed mimetypes for packages
        self._extensions = []  # Allowed package filename extensions

    def __str__(self):
        """
        string __str__(void)
        """

        return self._name

    @staticmethod
    def _normalize_packages(package):
        """Normalize a package string or sequence into a list of individual package arguments."""
        if isinstance(package, (list, tuple)):
            tokens = []
            for item in package:
                tokens.extend(str(item).split())
            return tokens
        return str(package).split()

    def install(self, package):
        """
        bool install(string package)
        """

        raise NotImplementedError

    def remove(self, package):
        """
        bool remove(string package)
        """

        raise NotImplementedError

    def search(self, pattern):
        """
        bool search(string pattern)
        """

        raise NotImplementedError

    def update_silent(self):
        """
        (bool, string) update_silent(void)
        """

        raise NotImplementedError

    def install_silent(self, package_set):
        """
        (bool, string) install_silent(list package_set)
        """

        raise NotImplementedError

    def remove_silent(self, package_set):
        """
        (bool, string) remove_silent(list package_set)
        """

        raise NotImplementedError

    def parse_package(self, fullname):
        """Parse canonical 'name_version_architecture.extension' into (name, version, arch)."""
        if not fullname:
            return '', '', ''

        base = fullname.strip()
        for ext in sorted(self._extensions, key=len, reverse=True):
            suffix = ext if ext.startswith('.') else f'.{ext}'
            if base.endswith(suffix):
                base = base[: -len(suffix)]
                break
        else:
            if '.' in base:
                base = base.rsplit('.', 1)[0]

        if base.endswith('_x86_64'):
            arch = 'x86_64'
            name_version = base[:-7]
        elif '_' in base:
            name_version, arch = base.rsplit('_', 1)
        else:
            return base, '', ''

        if '_' not in name_version:
            return name_version, '', arch

        if name_version.count('_') == 1:
            name, version = name_version.split('_', 1)
            return name, version, arch

        parts = name_version.split('_')
        split_idx = None
        for idx in range(1, len(parts)):
            if _VERSION_SEP_RE.match(parts[idx]):
                split_idx = idx
                break

        if split_idx is None:
            for idx in range(1, len(parts)):
                if _DIGIT_START_RE.match(parts[idx]):
                    split_idx = idx
                    break

        if split_idx is not None:
            return '_'.join(parts[:split_idx]), '_'.join(parts[split_idx:]), arch

        name, version = name_version.rsplit('_', 1)
        return name, version, arch

    def _get_installed_packages(self):
        """
        set _get_installed_packages(void)
        """
        if self._installed_cache is None:
            installed = set()
            for pkg in self.query_all():
                name, _, _ = self.parse_package(pkg)
                if name:
                    installed.add(name)
                    if ':' in name:
                        installed.add(name.split(':', 1)[0])
            self._installed_cache = installed

        return self._installed_cache

    def is_installed(self, package):
        """
        bool is_installed(string package)
        """
        return package.strip() in self._get_installed_packages()

    def clean_all(self):
        """
        bool clean_all(void)
        """

        raise NotImplementedError

    def query_all(self):
        """
        ordered list query_all(void)
        list format: name_version_architecture.extension
        """

        raise NotImplementedError

    def create_repos(self, protocol, server, repositories):
        """
        bool create_repos(string protocol, string server, list repositories)
        """

        raise NotImplementedError

    def import_server_key(self, file_key, server=None):
        """
        bool import_server_key(string file_key, string server=None)
        """

        raise NotImplementedError

    def get_system_architecture(self):
        """
        string get_system_architecture(void)
        """

        raise NotImplementedError

    def available_packages(self):
        """
        list available_packages(void)
        """

        raise NotImplementedError
