#!/usr/bin/env python3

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

# Minimal setup.py for compatibility with stdeb.
# All configuration is in pyproject.toml.
# This file handles translation building and installation.

import configparser
import glob
import os
import re
import subprocess

# Patch for stdeb compatibility with Python 3.12 (SafeConfigParser removed)
if not hasattr(configparser, 'SafeConfigParser'):
    configparser.SafeConfigParser = configparser.ConfigParser  # type: ignore
if not hasattr(configparser.ConfigParser, 'readfp'):
    configparser.ConfigParser.readfp = configparser.ConfigParser.read_file  # type: ignore

import setuptools
from setuptools import setup
from setuptools.command.build_py import build_py

try:
    from setuptools.command.install_data import install_data  # type: ignore
except ImportError:
    from distutils.command.install_data import install_data  # type: ignore

DOMAIN = 'migasfree'
PO_DIR = 'po'
MO_DIR = os.path.join('build', 'mo')

PACKAGES = [
    'migasfree_client',
    'migasfree_client.cli',
    'migasfree_client.devices',
    'migasfree_client.devices.plugins',
    'migasfree_client.pms',
    'migasfree_client.pms.plugins',
    'migasfree_client.services',
    'migasfree_client.utils',
]

INSTALL_REQUIRES = [
    'netifaces>=0.8',
    "jwcrypto>=0.5.0,<1.4; python_version < '3.7'",
    "jwcrypto>=1.4.2; python_version >= '3.7'",
    'requests>=2.4.3',
    'requests-toolbelt>=0.5.0',
    "rich>=9.5,<13; python_version < '3.7'",
    "rich>=13.0; python_version >= '3.7'",
    "cryptography>=2.5,<37; python_version < '3.7'",
    "cryptography>=37.0; python_version >= '3.7'",
    "distro; sys_platform != 'win32'",
    "python-magic; sys_platform != 'win32'",
    "python-magic-bin; sys_platform == 'win32'",
    "psutil; sys_platform == 'win32'",
    "pywin32; sys_platform == 'win32'",
]

DATA_FILES = [
    (
        'share/icons/hicolor/scalable/apps',
        [
            'icons/scalable/migasfree.svg',
            'icons/scalable/migasfree-server-network.svg',
        ],
    ),
    (
        'share/doc/migasfree-client',
        [
            'AUTHORS',
            'INSTALL',
            'LICENSE',
            'MANIFEST.in',
            'README.md',
            'migasfree-client.doap',
            'conf/migasfree.conf',
        ],
    ),
]


def _read_version():
    init_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'migasfree_client', '__init__.py')
    with open(init_path, encoding='utf-8') as f:
        match = re.search(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]", f.read(), re.MULTILINE)
    return match.group(1) if match else '5.0'


def _supports_pep621(setuptools_version=None):
    version_str = setuptools_version or getattr(setuptools, '__version__', '0')
    match = re.match(r'^(\d+)', str(version_str))
    return int(match.group(1)) >= 61 if match else False


def _build_setup_kwargs(setuptools_version=None):
    cmdclass = {
        'build_py': BuildData,
        'install_data': InstallData,
    }
    if _supports_pep621(setuptools_version):
        return {'cmdclass': cmdclass}

    return {
        'name': 'migasfree-client',
        'version': _read_version(),
        'description': 'Synchronizes a computer from a migasfree server',
        'author': 'Jose Antonio Chavarría',
        'author_email': 'jachavar@gmail.com',
        'license': 'GPL-3.0-or-later',
        'python_requires': '>=3.6',
        'install_requires': list(INSTALL_REQUIRES),
        'packages': list(PACKAGES),
        'data_files': list(DATA_FILES),
        'entry_points': {
            'console_scripts': [
                'migasfree = migasfree_client.__main__:main',
            ],
        },
        'cmdclass': cmdclass,
    }


def newer(source, target):
    """Check if source is newer than target."""
    try:
        return os.path.getmtime(source) > os.path.getmtime(target)
    except OSError:
        return True


class BuildData(build_py):
    """Build command that also compiles translations."""

    def run(self):
        # Compile translations
        for po in glob.glob(os.path.join(PO_DIR, '*.po')):
            lang = os.path.basename(po[:-3])
            mo = os.path.join(MO_DIR, lang, f'{DOMAIN}.mo')

            directory = os.path.dirname(mo)
            if not os.path.exists(directory):
                os.makedirs(directory)

            if newer(po, mo):
                try:
                    subprocess.call(['msgfmt', '-o', mo, po])
                except OSError as e:
                    print(f'Warning: msgfmt failed: {e}')

        # Run the standard build_py
        build_py.run(self)


class InstallData(install_data):  # type: ignore
    """Install command that includes compiled translations."""

    def _find_mo_files(self):
        data_files = []
        for mo in glob.glob(os.path.join(MO_DIR, '*', f'{DOMAIN}.mo')):
            lang = os.path.basename(os.path.dirname(mo))
            dest = os.path.join('share', 'locale', lang, 'LC_MESSAGES')
            data_files.append((dest, [mo]))
        self.data_files.extend(data_files)

    def run(self):
        self._find_mo_files()
        install_data.run(self)


setup(**_build_setup_kwargs())
