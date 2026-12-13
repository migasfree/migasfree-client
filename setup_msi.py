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

import glob
import os
import subprocess

from cx_Freeze import Executable, setup

# Import version from the package
from migasfree_client import __version__

DOMAIN = 'migasfree'
PO_DIR = 'po'
MO_DIR = os.path.join('build', 'mo')


def _compile_and_collect_mo_files():
    """Compile .po catalogs with msgfmt (when available) and return include_files entries."""
    include_entries = [('conf/migasfree.conf', 'conf/migasfree.conf')]
    for po_path in sorted(glob.glob(os.path.join(PO_DIR, '*.po'))):
        lang = os.path.basename(po_path[:-3])
        mo_path = os.path.join(MO_DIR, lang, f'{DOMAIN}.mo')
        os.makedirs(os.path.dirname(mo_path), exist_ok=True)
        if not os.path.exists(mo_path) or os.path.getmtime(po_path) > os.path.getmtime(mo_path):
            try:
                subprocess.call(['msgfmt', '-o', mo_path, po_path])
            except OSError as exc:
                print(f'Warning: msgfmt failed for {po_path}: {exc}')
        if os.path.isfile(mo_path):
            include_entries.append((mo_path, os.path.join('share', 'locale', lang, 'LC_MESSAGES', f'{DOMAIN}.mo')))
    return include_entries


# Dependencies are automatically detected, but they might need fine tuning.
build_exe_options = {
    'packages': [
        'os',
        'migasfree_client',
        'netifaces',
        'magic',
        'psutil',
        'requests',
        'requests_toolbelt',
        'jwcrypto',
        'cryptography',
        'rich',
        'win32com',
        'win32api',
        'win32net',
        'win32security',
        'win32ts',
    ],
    'excludes': ['tkinter', 'unittest', 'pydoc'],
    'include_files': _compile_and_collect_mo_files(),
}

# bdist_msi options for the Windows Installer
bdist_msi_options = {
    'add_to_path': True,
    'initial_target_dir': r'[ProgramFilesFolder]\migasfree_client',
    # cx_Freeze automatically generates an UpgradeCode based on the project name.
}

# base="Console" is used for CLI applications
base = 'Console'

setup(
    name='migasfree-client',
    version=__version__,
    description='Migasfree Client for Windows',
    options={
        'build_exe': build_exe_options,
        'bdist_msi': bdist_msi_options,
    },
    executables=[
        Executable(
            'migasfree_client/__main__.py',
            target_name='migasfree.exe',
            base=base,
        )
    ],
)
