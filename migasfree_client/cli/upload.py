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

import errno
import getpass
import gettext
import logging
import os
import sys

from ..command import MigasFreeCommand, lock_file_context
from ..settings import KEYS_PATH
from ..utils import ALL_OK, build_magic, sanitize_path

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeUpload']

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class MigasFreeUpload(MigasFreeCommand):
    _file = None
    _directory = None

    def __init__(self):
        super().__init__()
        self.PRIVATE_KEY = 'packager.pri'
        self._ssl_cert()
        self._init_url_request()

        self._private_key = os.path.join(KEYS_PATH, sanitize_path(self.migas_server), self.PRIVATE_KEY)
        self._public_key = os.path.join(KEYS_PATH, sanitize_path(self.migas_server), self.PUBLIC_KEY)
        self.api.keys = {'private': self._private_key, 'public': self._public_key}

    def _fetch_sign_keys(self, user, password, exit_on_error):
        return self.api.get_packager_keys(
            username=user,
            password=password,
            project=self.packager_project,
            exit_on_error=exit_on_error,
        )

    def _auto_register(self):
        self._show_message(_('Autoregistering computer...'))

        return self._save_sign_keys(self.auto_register_user, self.auto_register_password)

    def _usage_examples(self):
        self.console.print('\n' + _('Examples:'))

        self.console.print('  ' + _('Upload single package:'))
        self.console.print(f'\t{self.CMD} upload -f archive.pkg')
        self.console.print(f'\t{self.CMD} upload --file=archive.pkg\n')

        self.console.print('  ' + _('Upload package set:'))
        self.console.print(f'\t{self.CMD} upload -r local_directory')
        self.console.print(f'\t{self.CMD} upload --dir=local_directory\n')

    def _show_running_options(self):
        super()._show_running_options()

        self.console.print('\t{}: {}'.format(_('Project'), self.packager_project))
        self.console.print('\t{}: {}'.format(_('Store'), self.packager_store))
        self.console.print('\t{}: {}'.format(_('User'), self.packager_user))
        # self.console.print('\t{}: {}'.format(_("Password"), self.packager_pwd))
        if self._file:
            self.console.print('\t{}: {}'.format(_('File'), self._file))
        if self._directory:
            self.console.print('\t{}: {}'.format(_('Directory'), self._directory))
        self.console.print()

    def _left_parameters(self):
        if not self.packager_user:
            self.packager_user = input('{}: '.format(_('User to upload at server')))
            if not self.packager_user:
                logger.error(_('Empty user. Exiting %s.') % self.CMD)
                sys.exit(errno.EAGAIN)

        if not self.packager_pwd:
            self.packager_pwd = getpass.getpass('{}: '.format(_('User password')))

        if not self.packager_project:
            self.packager_project = input('{}: '.format(_('Project to upload at server')))
            if not self.packager_project:
                logger.error(_('Empty project. Exiting %s.') % self.CMD)
                sys.exit(errno.EAGAIN)

        if not self.packager_store:
            self.packager_store = input('{}: '.format(_('Store to upload at server')))
            if not self.packager_store:
                logger.error(_('Empty store. Exiting %s.') % self.CMD)
                sys.exit(errno.EAGAIN)

    def _upload_file(self):
        logger.debug('Upload file operation...')
        if not os.path.isfile(self._file):
            logger.error(_('File not found: %s'), self._file)
            sys.exit(errno.ENOENT)

        if not self._check_sign_keys(get_computer_id=False):
            sys.exit(errno.EPERM)

        logger.debug('Uploading file: %s', self._file)

        my_magic = build_magic()
        is_package = True
        if self.pms:
            is_package = my_magic.file(self._file) in self.pms._mimetype

        with self.console.status(''):
            response = self.api.upload_package(
                data={'project': self.packager_project, 'store': self.packager_store, 'is_package': is_package},
                upload_files=[os.path.abspath(self._file)],
                keys={'private': self._private_key, 'public': self._public_key},
                exit_on_error=False,
            )

        logger.debug('Uploading response: %s', response)
        if self._debug:
            self.error_console.log(f'Response: {response}')

        if response and 'error' in response:
            self.operation_failed(response['error']['info'])
            sys.exit(errno.EINPROGRESS)

        return self._create_repository() if is_package else True

    def _upload_set(self):
        logger.debug('Upload set operation...')
        if not os.path.isdir(self._directory):
            logger.error(_('Directory not found: %s'), self._directory)
            sys.exit(errno.ENOENT)

        if not self._check_sign_keys(get_computer_id=False):
            sys.exit(errno.EPERM)

        for _root, _dirs, _files in os.walk(self._directory):
            for _file in _files:
                _filename = os.path.join(_root, _file)

                if os.path.isfile(_filename):
                    logger.info(_('Uploading file: %s'), os.path.abspath(_filename))

                    with self.console.status(''):
                        response = self.api.upload_set(
                            data={
                                'project': self.packager_project,
                                'store': self.packager_store,
                                'packageset': self._directory,
                                'path': ''
                                if os.path.relpath(_root, self._directory) == '.'
                                else os.path.relpath(_root, self._directory),
                            },
                            upload_files=[os.path.abspath(_filename)],
                            keys={'private': self._private_key, 'public': self._public_key},
                            exit_on_error=False,
                        )

                    logger.debug('Uploading set response: %s', response)
                    if self._debug:
                        self.error_console.log(f'Response: {response}')

                    if response and 'error' in response:
                        self.operation_failed(response['error']['info'])
                        logger.error('Uploading set error: %s', response['error']['info'])
                        sys.exit(errno.EINPROGRESS)

        return self._create_repository()

    def _create_repository(self):
        self._show_message(_('Creating repository operation...'))

        packageset = self._file or self._directory

        with self.console.status(''):
            response = self.api.create_repository(
                data={'project': self.packager_project, 'packageset': packageset},
                keys={'private': self._private_key, 'public': self._public_key},
                exit_on_error=False,
            )

        logger.debug('Creating repository response: %s', response)
        if self._debug:
            self.error_console.log(f'Response: {response}')

        if response and 'error' in response:
            self.operation_failed(response['error']['info'])
            logger.error('Creating repository error: %s', response['error']['info'])
            sys.exit(errno.EINPROGRESS)

        return True

    def run(self, args=None):
        super().run(args)

        # assign config options
        if args.user:
            self.packager_user = args.user
        if args.password:
            self.packager_pwd = args.password
        if args.project:
            self.packager_project = args.project
        if args.store:
            self.packager_store = args.store

        # actions dispatcher
        if args.file:
            self._file = args.file
        elif args.dir:
            self._directory = args.dir
        else:
            self._usage_examples()

        self._left_parameters()
        self.auto_register_user = self.packager_user
        self.auto_register_password = self.packager_pwd

        if not self._quiet:
            self._show_running_options()

        with lock_file_context(self.CMD, self.LOCK_FILE):
            if self._file:
                self._upload_file()
            else:
                self._upload_set()

        sys.exit(ALL_OK)  # no error
