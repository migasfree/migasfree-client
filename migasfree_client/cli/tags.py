# Copyright (c) 2013-2026 Jose Antonio Chavarría <jachavar@gmail.com>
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

import collections
import errno
import gettext
import json
import logging
import sys

from rich.table import Table

from ..command import MigasFreeCommand, lock_file_context, require_computer_id, require_sign_keys
from ..utils import ALL_OK
from .sync import MigasFreeSync

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeTags']

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class MigasFreeTags(MigasFreeCommand):
    _tags = None
    _interactive = False

    def __init__(self):
        super().__init__()
        self._interactive = False

    def _usage_examples(self):
        self.console.print('\n' + _('Examples:'))

        examples = [
            (_('Get tags in server (JSON format):'), [f'{self.CMD} tags -g', f'{self.CMD} tags --get']),
            (
                _('Communicate tags to server (command line):'),
                [f'{self.CMD} tags -c tag...', f'{self.CMD} tags --communicate tag...'],
            ),
            (
                _('Communicate tags to server (interactive):'),
                [f'{self.CMD} tags -c', f'{self.CMD} tags --communicate'],
            ),
            (_('Set tags (command line):'), [f'{self.CMD} tags -s tag...', f'{self.CMD} tags --set tag...']),
            (_('Set tags (interactive):'), [f'{self.CMD} tags -s', f'{self.CMD} tags --set']),
            (
                _('Unsetting all tags (command line):'),
                [
                    f'{self.CMD} tags -s ""',
                    f'{self.CMD} tags --set ""',
                    f'{self.CMD} tags -c ""',
                    f'{self.CMD} tags --communicate ""',
                ],
            ),
        ]
        for title, cmds in examples:
            self.console.print(f'  {title}')
            for cmd in cmds:
                self.console.print(f'\t{cmd}')
            self.console.print()

    def _show_running_options(self):
        super()._show_running_options()

        self.console.print('\t{}: {}'.format(_('Tag list'), self._tags))
        self.console.print()

    def _sanitize(self, tag_list):
        sanitized = []
        if tag_list:
            tag_list = [item.replace('"', '').strip() for item in tag_list]
            for item in tag_list:
                if not item:
                    continue
                try:
                    _prefix, _value = item.split('-', 1)
                except ValueError:
                    msg = _('Tags must be in "prefix-value" format')
                    self.operation_failed(msg)
                    sys.exit(errno.ENODATA)
                sanitized.append(item)
            logger.info('Sanitized list: %s', sanitized)

        return sanitized

    def _select_tags(self, assigned, available):
        if not available:
            self.console.print()
            self.console.log(_('There is not available tags to select'), style='yellow')
            sys.exit(ALL_OK)

        if not sys.stdin.isatty():
            logger.warning('Interactive tag selection requires a TTY. Retaining current tags.')
            return list(assigned)

        available_tags = collections.OrderedDict(sorted(available.items()))
        items = []
        for tag_type, tags in available_tags.items():
            for tag in sorted(tags):
                items.append(
                    {
                        'tag': tag,
                        'type': tag_type,
                        'active': tag in assigned,
                    }
                )

        title = _('Change tags')
        subtitle = _('Please, select or toggle tags for this computer')

        while True:
            table = Table(
                title=f'[bold green]{title}[/bold green]\n[dim]{subtitle}[/dim]',
                show_header=True,
                header_style='bold cyan',
            )
            table.add_column('#', justify='right', style='dim', width=4)
            table.add_column(_('Status'), justify='center', width=8)
            table.add_column(_('Tag'), style='bold')
            table.add_column(_('Type'), style='magenta')

            for idx, item in enumerate(items, 1):
                status = '[green][X][/green]' if item['active'] else '[dim][ ][/dim]'
                table.add_row(str(idx), status, item['tag'], item['type'])

            self.console.print()
            self.console.print(table)
            self.console.print()
            self.console.print(
                _("Commands: numbers to toggle (e.g. '1 3'), 'all', 'none', [Enter] to confirm, 'q' to abort")
            )

            try:
                choice = input(_('Selection: ')).strip()
            except (EOFError, KeyboardInterrupt):
                self.console.print()
                sys.exit(ALL_OK)

            if choice.lower() in ('q', 'quit', 'exit', 'abort'):
                self.console.print(_('Tag selection aborted.'))
                sys.exit(ALL_OK)

            if choice == '':
                selected = [item['tag'] for item in items if item['active']]
                logger.debug('Selected tags: %s', selected)
                return selected

            if choice.lower() == 'all':
                for item in items:
                    item['active'] = True
                continue

            if choice.lower() == 'none':
                for item in items:
                    item['active'] = False
                continue

            tokens = choice.replace(',', ' ').split()
            valid_toggle = False
            for token in tokens:
                if token.isdigit():
                    idx = int(token)
                    if 1 <= idx <= len(items):
                        items[idx - 1]['active'] = not items[idx - 1]['active']
                        valid_toggle = True
                    else:
                        self.console.print(_('Index out of range: %s') % token, style='red')
                else:
                    matched = False
                    for item in items:
                        if item['tag'].lower() == token.lower():
                            item['active'] = not item['active']
                            matched = True
                            valid_toggle = True
                            break
                    if not matched:
                        self.console.print(_('Unknown tag or index: %s') % token, style='red')

            if not valid_toggle:
                self.console.print(_('No valid tags selected to toggle.'), style='yellow')

    @require_sign_keys
    @require_computer_id
    def get_assigned_tags(self):
        logger.debug('Getting assigned tags')
        response = self.api.get_assigned_tags(self._computer_id)
        return self._handle_response(response, success_msg=False)

    @require_sign_keys
    @require_computer_id
    def get_available_tags(self):
        logger.debug('Getting available tags')
        response = self.api.get_available_tags(self._computer_id, exit_on_error=False)
        return self._handle_response(response, success_msg=False)

    @require_sign_keys
    def set_tags(self):
        if self._interactive:
            self._tags = self._select_tags(
                assigned=self.get_assigned_tags(),
                available=self.get_available_tags(),
            )

        logger.debug('Setting tags: %s', self._tags)
        response = self.api.upload_tags(
            self._computer_id,
            self._tags,
            exit_on_error=False,
        )

        if 'error' in response:
            self.operation_failed(response['error']['info'])
            sys.exit(errno.ENODATA)

        self.console.print()
        self.operation_ok(_('Tags set: %s') % self._tags)

        return response

    @require_sign_keys
    def _apply_rules(self, rules):
        mfs = MigasFreeSync()
        mfs._debug = self._debug
        mfs._quiet = self._quiet
        mfs._json = getattr(self, '_json', False)
        mfs._init_command()

        # Update metadata
        mfs.upload_attributes()
        mfs.upload_faults()
        if self.pms:
            mfs.create_repositories()
            mfs.clean_pms_cache()

            software_before = self.pms.query_all()
            software_history = mfs.software_history(software_before)

            mfs.uninstall_packages(rules['remove'])
            mfs.install_mandatory_packages(rules['preinstall'])

            # Update metadata
            mfs.clean_pms_cache()

            mfs.install_mandatory_packages(rules['install'])

            mfs.upload_software(software_before, software_history)

    def run(self, args=None):
        is_get = bool(args and getattr(args, 'get', False))
        super().run(args, show_config=not is_get)
        if is_get:
            self._quiet = True
        if not self._quiet:
            self.console.print()

        if not args or not hasattr(args, 'cmd'):
            self._usage_examples()
            sys.exit(ALL_OK)

        # actions dispatcher
        if args.get:
            response = {
                'assigned': self.get_assigned_tags(),
                'available': self.get_available_tags(),
            }

            self.console.print(json.dumps(response, ensure_ascii=False), soft_wrap=True, markup=False)
            self.end_of_transmission()

        elif isinstance(args.set, list) or isinstance(args.communicate, list):
            self._check_user_is_root()
            provided_args = args.set if args.set is not None else args.communicate
            self._tags = self._sanitize(provided_args)
            self._interactive = len(provided_args) == 0 and not self._quiet

            if not self._quiet:
                self._show_running_options()

            if args.set is not None:
                with lock_file_context(self.CMD, self.LOCK_FILE):
                    rules = self.set_tags()
                    self._apply_rules(rules)
            else:
                self.set_tags()

            self.end_of_transmission()

        sys.exit(ALL_OK)
