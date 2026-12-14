#!/usr/bin/env python3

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

import argparse
import configparser
import datetime
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

_RPM_WEEKDAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
_RPM_MONTHS = ('', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def _read_version(project_root):
    init_path = os.path.join(project_root, 'migasfree_client', '__init__.py')
    with open(init_path, encoding='utf-8') as f:
        match = re.search(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]", f.read(), re.MULTILINE)
    if not match:
        raise RuntimeError(f'Could not determine version from {init_path}')
    return match.group(1)


def _read_distro_config(project_root, distro):
    cfg_path = os.path.join(project_root, 'setup.cfg.d', distro)
    if not os.path.isfile(cfg_path):
        raise FileNotFoundError(f'RPM distro config not found: {cfg_path}')

    parser = configparser.ConfigParser()
    parser.read(cfg_path, encoding='utf-8')
    section = parser['bdist_rpm'] if parser.has_section('bdist_rpm') else {}

    requires = [line.strip() for line in section.get('requires', '').splitlines() if line.strip()]
    return {
        'release': section.get('release', '1').strip() or '1',
        'doc_files': section.get('doc_files', '').strip(),
        'install_script': section.get('install-script', 'scripts/rpm-install.sh').strip(),
        'post_install': section.get('post-install', '').strip(),
        'post_uninstall': section.get('post-uninstall', '').strip(),
        'requires': requires,
    }


def _read_optional_script(project_root, rel_path):
    if not rel_path:
        return ''
    full_path = os.path.join(project_root, rel_path)
    if not os.path.isfile(full_path):
        return ''
    with open(full_path, encoding='utf-8') as f:
        lines = [line for line in f.read().splitlines() if not line.startswith('#!')]
    return '\n'.join(lines).strip()


def _read_install_script(project_root, rel_path):
    """Read RPM install script, separating RPM macro lines from shell commands."""
    full_path = os.path.join(project_root, rel_path)
    if not os.path.isfile(full_path):
        raise FileNotFoundError(f'RPM install script not found: {full_path}')

    macros = []
    body = []
    with open(full_path, encoding='utf-8') as f:
        for line in f.read().splitlines():
            if line.startswith('#!'):
                continue
            stripped = line.lstrip()
            if stripped.startswith(('%define ', '%global ')):
                macros.append(stripped)
            else:
                body.append(line)

    return macros, '\n'.join(body).strip()


def _format_rpm_changelog_date(today=None):
    """Return an English locale RPM changelog date (e.g. 'Mon Dec 14 2026')."""
    if today is None:
        today = datetime.date.today()
    return f'{_RPM_WEEKDAYS[today.weekday()]} {_RPM_MONTHS[today.month]} {today.day} {today.year}'


def generate_spec(project_root, distro, source_tarball):
    """Generate an RPM spec file compatible with Python 3.6 through Python 3.13+."""
    version = _read_version(project_root)
    cfg = _read_distro_config(project_root, distro)
    install_macros, install_body = _read_install_script(project_root, cfg['install_script'])
    tarball_name = os.path.basename(source_tarball)
    sdist_dir = tarball_name[:-7] if tarball_name.endswith('.tar.gz') else tarball_name

    lines = list(install_macros)
    lines.extend(
        [
            'Name:           migasfree-client',
            f'Version:        {version}',
            f'Release:        {cfg["release"]}%{{?dist}}',
            'Summary:        Synchronizes a computer from a migasfree server',
            'License:        GPL-3.0-or-later',
            'URL:            https://migasfree.org',
            f'Source0:        {tarball_name}',
            'BuildArch:      noarch',
            'BuildRequires:  python3-devel',
            'BuildRequires:  python3-setuptools',
            'BuildRequires:  gettext',
        ]
    )
    for req in cfg['requires']:
        lines.append(f'Requires:       {req}')

    lines.extend(
        [
            '',
            '%description',
            'Synchronizes a computer from a migasfree server.',
            '',
            '%prep',
            f'%setup -n {sdist_dir}',
            '',
            '%build',
            'python3 setup.py build',
            '',
            '%install',
            'rm -rf "%{buildroot}"',
            'export RPM_BUILD_ROOT="%{buildroot}"',
            install_body,
        ]
    )

    post_script = _read_optional_script(project_root, cfg['post_install'])
    if post_script:
        lines.extend(['', '%post', post_script])

    postun_script = _read_optional_script(project_root, cfg['post_uninstall'])
    if postun_script:
        lines.extend(['', '%postun', postun_script])

    lines.extend(['', '%files -f INSTALLED_FILES', '%defattr(-,root,root,-)'])
    if cfg['doc_files']:
        lines.append(f'%doc {cfg["doc_files"]}')
    lines.extend(
        [
            '',
            '%changelog',
            f'* {_format_rpm_changelog_date()} Jose Antonio Chavarría <jachavar@gmail.com> - {version}-{cfg["release"]}',
            '- Automated RPM package build',
            '',
        ]
    )

    return '\n'.join(lines)


def build_rpm(distro, project_root=None):
    """Build a noarch RPM package without using deprecated setup.py bdist_rpm."""
    if not shutil.which('rpmbuild'):
        raise RuntimeError('rpmbuild executable not found in PATH')

    root = os.path.abspath(project_root or os.path.join(os.path.dirname(__file__), '..', '..'))
    dist_dir = os.path.join(root, 'dist')
    os.makedirs(dist_dir, exist_ok=True)

    with tempfile.TemporaryDirectory() as topdir:
        for subdir in ('BUILD', 'RPMS', 'SOURCES', 'SPECS', 'SRPMS'):
            os.makedirs(os.path.join(topdir, subdir), exist_ok=True)

        sources_dir = os.path.join(topdir, 'SOURCES')
        subprocess.check_call([sys.executable, 'setup.py', 'sdist', '--dist-dir', sources_dir], cwd=root)

        tarballs = sorted(glob.glob(os.path.join(sources_dir, '*.tar.gz')))
        if not tarballs:
            raise RuntimeError('Source tarball was not generated by setup.py sdist')

        spec_content = generate_spec(root, distro, tarballs[0])
        spec_path = os.path.join(topdir, 'SPECS', 'migasfree-client.spec')
        with open(spec_path, 'w', encoding='utf-8') as f:
            f.write(spec_content)

        subprocess.check_call(
            ['rpmbuild', '-bb', '--define', f'_topdir {topdir}', spec_path],
            cwd=root,
        )

        copied = []
        for rpm_file in glob.glob(os.path.join(topdir, 'RPMS', '**', '*.rpm'), recursive=True):
            dest = os.path.join(dist_dir, os.path.basename(rpm_file))
            shutil.copy2(rpm_file, dest)
            copied.append(dest)
        return copied


def main():
    parser = argparse.ArgumentParser(description='Build migasfree-client RPM package without distutils/bdist_rpm.')
    parser.add_argument('distro', help='Target RPM distro config name under setup.cfg.d/ (e.g. fedora, centos)')
    args = parser.parse_args()

    built_rpms = build_rpm(args.distro)
    for rpm_path in built_rpms:
        print(f'Built RPM: {rpm_path}')


if __name__ == '__main__':
    main()
