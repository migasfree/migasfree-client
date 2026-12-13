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

import contextlib
import logging
import os
import re
import shutil
import tempfile

from ..utils import ALL_OK, execute, sanitize_path, write_file, write_file_if_changed
from .pms import Pms, invalidate_installed_cache

__author__ = 'Jose Antonio Chavarría'
__license__ = 'GPLv3'

logger = logging.getLogger('migasfree_client')


@Pms.register('Apt')
class Apt(Pms):
    """
    PMS for apt based systems (Debian, Ubuntu, Mint, Zorin, ...)
    """

    def __init__(self):
        super().__init__()

        self._name = 'apt'  # Package Management System name
        self._pm = '/usr/bin/dpkg'  # Package Manager command
        self._pms = ['env', 'DEBIAN_FRONTEND=noninteractive', '/usr/bin/apt-get']  # Package Management System command
        self._repo_dir = '/etc/apt/sources.list.d'  # Repositories path
        self._keyring_dir = '/etc/apt/trusted.gpg.d'

        self._repo_list = 'migasfree.list'
        self._repo_sources = 'migasfree.sources'

        self._mimetype = [
            'application/x-debian-package',
            'application/vnd.debian.binary-package',
        ]
        self._extensions = ['deb']

        self._pms_search = '/usr/bin/apt-cache'
        self._pms_query = '/usr/bin/dpkg-query'

        self._silent_options = [
            '-o',
            'APT::Get::Purge=true',
            '-o',
            'Dpkg::Options::=--force-confdef',
            '-o',
            'Dpkg::Options::=--force-confold',
            '-o',
            'Debug::pkgProblemResolver=1',
            '--assume-yes',
            '--allow-downgrades',
            '--allow-change-held-packages',
            '--allow-unauthenticated',
            '--auto-remove',
        ]

    @invalidate_installed_cache
    def install(self, package):
        """
        bool install(string package)
        """

        cmd = [*self._pms, 'install', '-o', 'APT::Get::Purge=true', *self._normalize_packages(package)]
        logger.debug(' '.join(cmd))

        return execute(cmd)[0] == ALL_OK

    @invalidate_installed_cache
    def remove(self, package):
        """
        bool remove(string package)
        """

        cmd = [*self._pms, 'purge', *self._normalize_packages(package)]
        logger.debug(' '.join(cmd))

        return execute(cmd)[0] == ALL_OK

    def search(self, pattern):
        """
        bool search(string pattern)
        """

        cmd = [self._pms_search, 'search', pattern.strip()]
        logger.debug(' '.join(cmd))

        return execute(cmd)[0] == ALL_OK

    @invalidate_installed_cache
    def update_silent(self):
        """
        (bool, string) update_silent(void)
        """

        cmd = [*self._pms, *self._silent_options, 'dist-upgrade']
        logger.debug(' '.join(cmd))

        ret, output, error = execute(cmd, interactive=False, verbose=True)

        return ret == ALL_OK, f'{output}{error}'

    @invalidate_installed_cache
    def _execute_silent(self, action, package_set):
        """
        (bool, string) _execute_silent(string action, list package_set)
        Common logic for install_silent and remove_silent
        """

        if not isinstance(package_set, list):
            return False, f'package_set is not a list: {package_set}'

        # Performance Optimization: Get all installed packages once to avoid N+1 processes
        installed = self._get_installed_packages()

        if action == 'install':
            package_set = [pkg.strip() for pkg in package_set if pkg.strip() not in installed]
        elif action == 'purge':
            package_set = [pkg.strip() for pkg in package_set if pkg.strip() in installed]

        if not package_set:
            return True, None

        cmd = [*self._pms, *self._silent_options, action, *package_set]
        logger.debug(' '.join(cmd))

        ret, output, error = execute(cmd, interactive=False, verbose=True)

        return ret == ALL_OK, f'{output}{error}'

    def install_silent(self, package_set):
        """
        (bool, string) install_silent(list package_set)
        """

        return self._execute_silent('install', package_set)

    def remove_silent(self, package_set):
        """
        (bool, string) remove_silent(list package_set)
        """

        return self._execute_silent('purge', package_set)

    _APT_LISTS_DIR = '/var/lib/apt/lists'

    @classmethod
    def _clean_apt_lists(cls, lists_dir=None):
        """Remove cached APT index files while preserving the lists directory and lock file."""
        target_dir = lists_dir or cls._APT_LISTS_DIR
        if not os.path.isdir(target_dir) or os.path.islink(target_dir):
            return

        for entry in os.listdir(target_dir):
            if entry == 'lock':
                continue
            entry_path = os.path.join(target_dir, entry)
            if os.path.islink(entry_path) or not os.path.isdir(entry_path):
                with contextlib.suppress(OSError):
                    os.unlink(entry_path)
            elif entry == 'partial':
                for sub_entry in os.listdir(entry_path):
                    if sub_entry == 'lock':
                        continue
                    sub_path = os.path.join(entry_path, sub_entry)
                    if os.path.islink(sub_path) or not os.path.isdir(sub_path):
                        with contextlib.suppress(OSError):
                            os.unlink(sub_path)
                    else:
                        shutil.rmtree(sub_path, ignore_errors=True)
            else:
                shutil.rmtree(entry_path, ignore_errors=True)

    @invalidate_installed_cache
    def clean_all(self):
        """
        bool clean_all(void)
        """

        cmd = [*self._pms, 'clean']
        logger.debug(' '.join(cmd))

        if execute(cmd, interactive=False)[0] == ALL_OK:
            self._clean_apt_lists()

            cmd = [*self._pms, '-o', 'Acquire::Languages=none', '--assume-yes', 'update']
            logger.debug(' '.join(cmd))

            return execute(cmd, interactive=False, verbose=True)[0] == ALL_OK

        return False

    def query_all(self):
        """
        ordered list query_all(void)
        list format: name_version_architecture.extension
        """

        cmd = [self._pm, '--list']
        logger.debug(' '.join(cmd))

        packages = execute(cmd, interactive=False)[1].strip().splitlines()
        if not packages:
            return []

        pattern = re.compile(r'^ii\s+(\S+)\s+(\S+)\s+(\S+)')
        result = [
            f'{match.group(1)}_{match.group(2)}_{match.group(3)}.deb'
            for match in (pattern.match(line) for line in packages)
            if match
        ]

        return result

    def _get_keyring_path(self, server):
        server_host = server.rsplit('/', 1)[-1]
        return os.path.join(self._keyring_dir, f'{sanitize_path(server_host)}.gpg').replace('\\', '/')

    def _adapt_sources(self, sources_content, server, repos_options):
        """
        Adds missing fields in each block of sources content (deb822)
        """

        key_path = self._get_keyring_path(server)

        # Map list options to deb822 fields
        opt_to_field = {
            'signed-by': 'Signed-By',
            'arch': 'Architectures',
            'check-valid-until': 'Check-Valid-Until',
            'trusted': 'Trusted',
            'allow-insecure': 'Allow-Insecure',
            'pdiffs': 'PDiffs',
            'by-hash': 'By-Hash',
            'languages': 'Languages',
            'allow-weak': 'Allow-Weak',
            'allow-downgrade-to-insecure': 'Allow-Downgrade-To-Insecure',
        }

        # blocks separated by empty line (one or more newlines)
        blocks = re.split(r'\n\s*\n', sources_content.strip())
        new_blocks = []

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            lines = block.splitlines()
            block_fields = {}
            for line in lines:
                if ':' in line:
                    k, v = line.split(':', 1)
                    block_fields[k.strip().lower()] = v.strip()

            # Try to match this block with one of our repos_options by URI
            # (URIs in deb822 usually have a trailing slash)
            block_uri = block_fields.get('uris', '').rstrip('/')
            options = {}
            for ro in repos_options:
                if ro['uri'].rstrip('/') == block_uri:
                    options = ro['options']
                    break

            # If no options found by URI, at least we must have the server key
            if not options:
                options = {'signed-by': key_path}

            for opt_k, opt_v in options.items():
                field_name = opt_to_field.get(opt_k.lower())
                if not field_name:
                    continue

                field_lower = field_name.lower()
                if field_lower not in block_fields or not block_fields[field_lower]:
                    # If field exists but empty, replace it in lines
                    field_found_in_lines = False
                    for i, line in enumerate(lines):
                        if line.strip().lower().startswith(f'{field_lower}:'):
                            lines[i] = f'{field_name}: {opt_v}'
                            field_found_in_lines = True
                            break

                    if not field_found_in_lines:
                        lines.append(f'{field_name}: {opt_v}')

                    block_fields[field_lower] = opt_v

            new_blocks.append('\n'.join(lines))

        return '\n\n'.join(new_blocks)

    def _convert_list_to_sources(self, list_content, server, repos_options):
        """
        Converts formatted content .list to .sources format using 'apt modernize-sources'

        Returns .sources content as string, or None if it fails
        """

        # Security Hardening: Use TemporaryDirectory for safer cleanup
        with tempfile.TemporaryDirectory() as tmp_dir:
            list_path = os.path.join(tmp_dir, self._repo_list)

            if not write_file(list_path, list_content):
                logger.error('Error writing temp file %s', list_path)
                return ''

            # apt modernize-sources converts <file>.list to <file>.sources
            # and creates a .list.bak
            # We must override Dir::Etc configuration to point to our temp dir,
            # otherwise it ignores the argument and looks at system sources.
            # IMPORTANT: Do NOT use /dev/null as SourceList — apt may try to
            # back it up or modify it, corrupting /dev/null when running as root.
            # The empty file must live outside SourceParts (tmp_dir), otherwise
            # apt modernize-sources will process it and then fail to re-read it.
            main_dir = os.path.join(tmp_dir, 'main')
            os.makedirs(main_dir)
            empty_source_list = os.path.join(main_dir, 'sources.list')
            write_file(empty_source_list, '')
            cmd = [
                '/usr/bin/apt',
                '-o',
                f'Dir::Etc::SourceList={empty_source_list}',
                '-o',
                f'Dir::Etc::SourceParts={tmp_dir}',
                'modernize-sources',
                '--assume-yes',
            ]
            logger.debug(' '.join(cmd))
            ret, _, err = execute(cmd, interactive=False)
            if ret != ALL_OK:
                logger.error('apt modernize-sources failed: %s', str(err))
                return ''

            sources_path = os.path.join(tmp_dir, self._repo_sources)
            if not os.path.isfile(sources_path):
                logger.error('Generated .sources file not found: %s', sources_path)
                return ''

            with open(sources_path, encoding='utf-8') as f:
                sources_content = f.read()

            return self._adapt_sources(sources_content, server, repos_options)

    def _get_pms_version(self):
        """
        Detects APT version (if fails, default to 2.x for compatibility)
        """

        # Shell Reduction: Use Python regex instead of awk/pipes
        cmd = [self._pms[2], '--version']
        ret, output, _ = execute(cmd, interactive=False)

        if ret != ALL_OK or not output:
            return (2, 0)

        # Expected format: "apt 2.9.21 (amd64)"
        match = re.search(r'apt\s+(\d+)\.(\d+)(?:\.(\d+))?', output)
        if not match:
            return (2, 0)

        logger.debug('Detected APT version: %s', match.group(0))

        return tuple(int(x) for x in match.groups() if x is not None)

    def create_repos(self, protocol, server, repositories):
        """
        bool create_repos(string protocol, string server, list repositories)
        """

        key_path = self._get_keyring_path(server)
        new_content = []
        repos_options = []

        def clean_brackets(match):
            opts = match.group(1).strip()
            parts = opts.split()
            cleaned_parts = []
            for p in parts:
                if '=' in p:
                    k, v = p.split('=', 1)
                    cleaned_parts.append(f'{k.lower()}={v}')
                else:
                    cleaned_parts.append(p)
            return f'[{" ".join(cleaned_parts)}]'

        for repo in repositories:
            template = repo.get('source_template', '')
            if not template:
                continue

            # Inject Signed-By if missing in the template
            if 'signed-by=' not in template.lower():
                if ' [' in template:
                    template = template.replace(' [', f' [signed-by={key_path} ', 1)
                else:
                    template = re.sub(r'^(deb(?:-src)?)\s+', rf'\1 [signed-by={key_path}] ', template)

            # Cleanup and normalize options in brackets: remove extra spaces and lowercase keys
            # to help 'apt modernize-sources' recognize them.
            template = re.sub(r'\[([^\]]+)\]', clean_brackets, template)

            formatted_template = template.format(protocol=protocol, server=server)
            new_content.append(formatted_template)

            # Store options for later deb822 adaptation if needed
            match = re.search(r'\[([^\]]+)\]\s+(\S+)', formatted_template)
            if match:
                opts_str, uri = match.groups()
                opts = {}
                for part in opts_str.split():
                    if '=' in part:
                        k, v = part.split('=', 1)
                        opts[k.lower()] = v
                repos_options.append({'uri': uri, 'options': opts})
            else:
                # No brackets, but maybe it has a URI
                match = re.search(r'^(?:deb(?:-src)?)\s+(\S+)', formatted_template)
                if match:
                    repos_options.append({'uri': match.group(1), 'options': {'signed-by': key_path}})

        content = ''.join(new_content)
        list_path = os.path.join(self._repo_dir, self._repo_list)
        sources_path = os.path.join(self._repo_dir, self._repo_sources)
        if not content:
            try:
                for path in (list_path, sources_path):
                    if os.path.isfile(path):
                        os.remove(path)
                return True
            except OSError as e:
                logger.error('Error removing repository file: %s', str(e))
                return False

        # Choose format by APT version
        self._repo = list_path

        try:
            apt_version = self._get_pms_version()
            if apt_version[0] >= 3:
                sources_content = self._convert_list_to_sources(content, server, repos_options)
                if sources_content:
                    content = sources_content
                    self._repo = sources_path
                else:
                    logger.warning('Failed to convert repos to .sources format, falling back to .list')

            # Clean up the format not in use to avoid duplicates
            other_repo = sources_path if self._repo == list_path else list_path
            if os.path.isfile(other_repo):
                os.remove(other_repo)

        except (AttributeError, ValueError, IndexError) as e:
            logger.debug('Error detecting APT version or converting sources: %s', str(e))

        logger.debug('Creating repos: %s', self._repo)

        return write_file_if_changed(self._repo, content)

    def import_server_key(self, file_key, server=None):
        """
        bool import_server_key(string file_key, string server=None)
        """

        key_target = (
            self._get_keyring_path(server)
            if server
            else os.path.join(self._keyring_dir, f'{os.path.basename(file_key)}.gpg')
        )
        cmd = ['gpg', '--batch', '--no-tty', '--output', key_target, '--dearmor', '--yes', file_key]
        logger.debug(' '.join(cmd))

        if execute(cmd, interactive=False)[0] != ALL_OK:
            return False

        if os.path.isfile(key_target):
            with contextlib.suppress(OSError):
                os.chmod(key_target, 0o644)

        return True

    def get_system_architecture(self):
        """
        string get_system_architecture(void)
        """

        # Shell Reduction: Avoid subshell-based echo
        cmd = [self._pm, '--print-architecture']
        logger.debug(' '.join(cmd))
        ret, arch, _ = execute(cmd, interactive=False)

        cmd = [self._pm, '--print-foreign-architectures']
        logger.debug(' '.join(cmd))
        _, foreign_arch, _ = execute(cmd, interactive=False)

        if ret != ALL_OK:
            return ''

        result = f'{arch.strip()} {foreign_arch.strip()}'.strip()
        logger.debug('System architecture: %s', result)

        return result

    def available_packages(self):
        """
        list available_packages(void)
        """

        cmd = [self._pms_search, 'pkgnames']
        logger.debug(' '.join(cmd))

        ret, output, _ = execute(cmd, interactive=False)

        return sorted(output.strip().splitlines()) if ret == ALL_OK else []
