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
import copy
import errno
import gettext
import json
import logging
import os
import re
import shlex
import signal
import sys
import tempfile
from collections import defaultdict
from datetime import datetime

from .. import (
    availability,
    settings,
    utils,
)
from ..command import MigasFreeCommand, lock_file_context, require_computer_id, require_sign_keys
from ..services.evaluator import CodeEvaluatorService
from ..services.hardware import (
    HardwareCaptureError,
    HardwareParseError,
    HardwareService,
    HardwareServiceError,
    HardwareUploadError,
)
from ..services.software import SoftwareService

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeSync']

_VALID_EVENT_KEY_RE = re.compile(r'^[A-Za-z0-9_]+$')

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


class MigasFreeSync(MigasFreeCommand):
    _graphic_user = None

    _pms_status_ok = True  # indicates the status of transactions with PMS

    def __init__(self):
        signal.signal(signal.SIGINT, self._exit_gracefully)
        signal.signal(signal.SIGTERM, self._exit_gracefully)
        if utils.is_linux():
            signal.signal(signal.SIGQUIT, self._exit_gracefully)

        super().__init__()
        self._init_environment()
        self._init_services()

    def _init_services(self):
        self.hardware_service = HardwareService(api=self.api)
        self.software_service = SoftwareService(pms=self.pms, api=self.api)
        self.evaluator_service = CodeEvaluatorService()

    def _init_command(self):
        super()._init_command()
        self._init_services()

    def _init_environment(self):
        graphic_pid, graphic_process = utils.get_graphic_pid()
        logger.debug('Graphic pid: %s', graphic_pid)
        logger.debug('Graphic process: %s', graphic_process)

        if not graphic_pid:
            self._graphic_user = os.environ.get('USER') or os.environ.get('USERNAME') or ''
            logger.warning('No detected graphic process')
        else:
            self._graphic_user = utils.get_graphic_user(graphic_pid)
            user_display = utils.get_user_display_graphic(graphic_pid)
            logger.debug('Graphic display: %s', user_display)

        logger.debug('Graphic user: %s', self._graphic_user)

    def _exit_gracefully(self, signal_number, frame):
        sys.exit(errno.EINPROGRESS)

    @contextlib.contextmanager
    def _sync_execution_context(self, operation_name):
        try:
            yield
        except SystemExit as exc:
            if exc.code not in (None, 0, utils.ALL_OK, errno.EAGAIN):
                self._report_error(_('%s interrupted or failed (exit code %s)') % (operation_name, exc.code))
                self.upload_execution_errors()
            raise
        except KeyboardInterrupt:
            self._report_error(_('%s interrupted by user') % operation_name)
            self.upload_execution_errors()
            raise
        except Exception as exc:
            logger.exception('Unexpected error during %s: %s', operation_name, exc)
            self._report_error(_('%s error: %s') % (operation_name, exc))
            self.upload_execution_errors()
            raise

    def _show_running_options(self):
        super()._show_running_options()
        self.console.print('\t{}: {}'.format(_('Graphic user'), self._graphic_user))
        self.console.print()

    # Evaluator service delegation methods
    @staticmethod
    def _format_eval_error(name, code, error):
        clean_code = code.replace('\r', '').strip()
        msg = _('Name: "%s"\n') % name
        msg += _('Code "%s" with error: %s') % (clean_code, error)
        return msg

    def _eval_code(self, name, lang, code):
        ret, output, error = self.evaluator_service.eval_code(
            name=name,
            lang=lang,
            code=code,
        )
        if ret != 0:
            self._write_error(self._format_eval_error(name, code, error))
        return ret, output, error

    def _eval_attributes(self, properties):
        self.show_stage(_('Evaluating attributes...'), stage='attributes')
        with self.console.status(''):
            payload, results = self.evaluator_service.eval_attributes(
                computer_id=self._computer_id,
                computer_name=self.migas_computer_name,
                graphic_user=self._graphic_user,
                properties=properties,
            )

        for item in results:
            if item['ret'] != 0:
                self._write_error(self._format_eval_error(item['prefix'], item['code'], item['error']))
            if item['ret'] == 0 and item['output'].strip() != '':
                self.operation_ok(f'{item["prefix"]}: {item["output"]}')
            elif item['error']:
                self.operation_failed(f'{item["prefix"]}: {item["error"]}')
                self._write_error(_('Error: property %s without value') % item['prefix'])

        return payload

    def _eval_faults(self, fault_definitions):
        self.show_stage(_('Executing faults...'), stage='faults')
        with self.console.status(''):
            payload, results = self.evaluator_service.eval_faults(
                computer_id=self._computer_id,
                fault_definitions=fault_definitions,
            )

        for item in results:
            if item['ret'] == 0:
                info = f'{item["name"]}: {item["output"]}'
                if item['output']:
                    self.operation_failed(info)
                else:
                    self.operation_ok(info)
            else:
                self._write_error(self._format_eval_error(item['name'], item['code'], item['error']))
                self.operation_failed(f'{item["name"]}: {item["error"]}')

        return payload

    # Hardware service delegation methods
    @require_computer_id
    def hardware_capture_is_required(self):
        with self.console.status(''):
            try:
                return self.hardware_service.capture_is_required(self._computer_id)
            except HardwareServiceError as exc:
                self.operation_failed(str(exc))
                sys.exit(errno.ENODATA)

    @require_computer_id
    def update_hardware_inventory(self):
        self.show_stage(_('Capturing hardware information...'), stage='hardware')
        with self.console.status(''):
            try:
                hardware = self.hardware_service.capture_inventory()
            except HardwareCaptureError as exc:
                self._report_error(_('lshw command failed: %s') % str(exc))
                return False
            except HardwareParseError as exc:
                self.show_stage(_('Parsing hardware information...'), stage='hardware')
                self._report_error(f'{_("Hardware information")}: {exc!s}')
                return False

        self.operation_ok()
        self.show_stage(_('Sending hardware information...'), stage='hardware')
        try:
            self.hardware_service.upload_inventory(self._computer_id, hardware)
        except HardwareUploadError as exc:
            self._report_error(str(exc))
            return False

        self.operation_ok()
        return True

    # Software service delegation methods
    @staticmethod
    def software_history(software):
        return SoftwareService.software_history(software)

    def create_repositories(self):
        self._check_pms()

        repos = self.get_repositories()

        server = self.migas_server
        if self.migas_package_proxy_cache:
            server = f'{self.migas_package_proxy_cache}/{server}'

        self.show_stage(_('Creating repositories...'), stage='repositories')
        ret = self.pms.create_repos(self.migas_protocol, server, repos)
        if ret:
            self.operation_ok()
        else:
            self._pms_status_ok = False
            self._report_error(_('Error creating repositories: %s') % repos)

        return ret

    def clean_pms_cache(self):
        """clean cache of Package Management System"""
        self._check_pms()

        self.show_stage(_('Getting repositories metadata...'), stage='metadata')
        ret = self.pms.clean_all()
        if ret:
            self.operation_ok()
        else:
            self._report_error(_('Error getting repositories metadata'))

        return ret

    def uninstall_packages(self, packages):
        self._check_pms()

        self.show_stage(_('Uninstalling packages...'), stage='uninstall')
        ret, error = self.pms.remove_silent(packages)
        if ret:
            self.operation_ok()
        else:
            self._pms_status_ok = False
            self._report_error(_('Error uninstalling packages: %s') % error)

        return ret

    def install_mandatory_packages(self, packages):
        self._check_pms()

        self.show_stage(_('Installing mandatory packages...'), stage='install')
        ret, error = self.pms.install_silent(packages)
        if ret:
            self.operation_ok()
        else:
            self._pms_status_ok = False
            self._report_error(_('Error installing packages: %s') % error)

        return ret

    def _update_packages(self):
        self._check_pms()

        self.show_stage(_('Updating packages...'), stage='update')
        ret, error = self.pms.update_silent()
        if ret:
            self.operation_ok()
        else:
            self._pms_status_ok = False
            self._report_error(_('Error updating packages: %s') % error)

        return ret

    def mandatory_pkgs(self):
        response = self.get_mandatory_packages()
        if not response:
            return

        if 'remove' in response:
            self.uninstall_packages(response['remove'])
        if 'install' in response:
            self.install_mandatory_packages(response['install'])

    @require_computer_id
    def upload_software(self, before, history):
        self._check_pms()

        after, history, has_diff = self.software_service.compute_diff(before, history)
        if has_diff and not self._json and not self._quiet:
            self._show_message(_('Software diff'))
            self.console.print(history)

        self.show_stage(_('Uploading software...'), stage='software')
        response = self.software_service.upload_software(
            computer_id=self._computer_id,
            inventory=after,
            history=history,
            api=self.api,
        )
        return self._handle_response(response)

    def _usage_examples(self):
        self.console.print('\n' + _('Examples:'))

        self.console.print('  ' + _('Register computer at server:'))
        self.console.print(f'\t{self.CMD} register\n')

        self.console.print('  ' + _('Synchronize computer with server:'))
        self.console.print(f'\t{self.CMD} sync\n')

        self.console.print('  ' + _('Search package:'))
        self.console.print(f'\t{self.CMD} search bluefish\n')

        self.console.print('  ' + _('Install package:'))
        self.console.print(f'\t{self.CMD} install bluefish\n')

        self.console.print('  ' + _('Purge package:'))
        self.console.print(f'\t{self.CMD} purge bluefish\n')

        self.console.print('  ' + _('Get computer traits at server:'))
        self.console.print(f'\t{self.CMD} traits\n')
        self.console.print(f'\t{self.CMD} traits SET\n')
        self.console.print(f'\t{self.CMD} traits CID id\n')

    def get_repos_key(self):
        self._show_message(_('Getting repositories key...'))

        response = self.api.get_repositories_keys(exit_on_error=False)
        logger.debug('Response get_repos_key: %s', response)

        if isinstance(response, dict) and 'error' in response:
            return False

        key_content = response.get('public_key') if isinstance(response, dict) else response
        if not key_content:
            return False

        key_bytes = key_content.encode('utf-8') if isinstance(key_content, str) else key_content
        tmp_key_file = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', delete=False) as f_key:
                tmp_key_file = f_key.name
                f_key.write(key_bytes)
        except OSError:
            msg = _('Error writing key file')
            self.operation_failed(msg)
            logger.error(msg)
            return False

        try:
            try:
                imported = self.pms.import_server_key(tmp_key_file, server=self.migas_server)
            except TypeError:
                imported = self.pms.import_server_key(tmp_key_file)

            if imported:
                self.operation_ok()
            else:
                _msg = _('ERROR: not import repositories key: %s!') % tmp_key_file
                self.operation_failed(_msg)
                logger.error(_msg)
                return False
        finally:
            if tmp_key_file and os.path.exists(tmp_key_file):
                with contextlib.suppress(OSError):
                    os.remove(tmp_key_file)

        return True

    @require_computer_id
    def get_properties(self):
        self._show_message(_('Getting properties...'))
        with self.console.status(''):
            response = self.api.get_properties(self._computer_id)
        return self._handle_response(response)

    @require_computer_id
    def get_fault_definitions(self):
        self._show_message(_('Getting fault definitions...'))
        with self.console.status(''):
            response = self.api.get_fault_definitions(self._computer_id, exit_on_error=False)
        return self._handle_response_with_default(response, default='')

    @require_computer_id
    def get_repositories(self):
        if not self.get_repos_key():
            sys.exit(errno.EPERM)

        self._show_message(_('Getting repositories...'))
        with self.console.status(''):
            response = self.api.get_repositories(self._computer_id, exit_on_error=False)
        return self._handle_response_with_default(response, default=[])

    @require_computer_id
    def get_mandatory_packages(self):
        self._show_message(_('Getting mandatory packages...'))
        with self.console.status(''):
            response = self.api.get_mandatory_packages(self._computer_id, exit_on_error=False)
        return self._handle_response_with_default(response, default=None)

    @require_computer_id
    def get_devices(self):
        """Get assigned devices. Returns {'logical': [...], 'default': int}."""
        self._show_message(_('Getting devices...'))
        with self.console.status(''):
            response = self.api.get_devices(self._computer_id, exit_on_error=False)
        return self._handle_response_with_default(response, default=None)

    @require_computer_id
    def get_traits(self):
        if not self._quiet:
            self._show_message(_('Getting traits...'))

        with self.console.status(''):
            response = self.api.get_traits(self._computer_id)

        if 'error' in response:
            self.operation_failed(response['error']['info'])
            sys.exit(errno.ENODATA)

        if not self._quiet:
            self.operation_ok()

        return response

    def upload_old_errors(self):
        """
        if there are old errors, upload them to server
        """
        if os.path.isfile(self.ERROR_FILE) and os.stat(self.ERROR_FILE).st_size:
            if not self._computer_id:
                self.get_computer_id()

            self.show_stage(_('Uploading old errors...'), stage='connection')
            with self.console.status(''):
                response = self.api.upload_errors(
                    self._computer_id,
                    utils.read_file(self.ERROR_FILE, 'r'),
                    exit_on_error=True,
                )
                logger.debug('Response upload_old_errors: %s', response)

            self.operation_ok()
            os.remove(self.ERROR_FILE)

        self._url_request._check_tmp_path()
        with contextlib.suppress(OSError), open(self.ERROR_FILE, 'wb'):
            pass

    def upload_execution_errors(self):
        has_errors = False
        try:
            has_errors = os.stat(self.ERROR_FILE).st_size > 0
        except OSError:
            has_errors = False

        if has_errors:
            if not self._computer_id:
                with contextlib.suppress(Exception):
                    self.get_computer_id()

            self.show_stage(_('Sending errors to server...'), stage='connection')
            with self.console.status(''):
                try:
                    response = self.api.upload_errors(
                        self._computer_id,
                        utils.read_file(self.ERROR_FILE, 'r'),
                        exit_on_error=False,
                    )
                except Exception as e:
                    logger.warning('Error requesting upload_errors: %s', e)
                    response = {'error': {'info': str(e), 'code': errno.EIO}}

            is_error = isinstance(response, dict) and 'error' in response
            if is_error:
                self.operation_failed(_('Failed to send errors to server'))
            else:
                self.operation_ok()
                if not self._debug:
                    with contextlib.suppress(OSError):
                        os.remove(self.ERROR_FILE)

    def upload_attributes(self):
        response = self.get_properties()

        attributes = self._eval_attributes(response)
        logger.debug('Attributes to send: %s', attributes)

        self.show_stage(_('Uploading attributes...'), stage='attributes')
        with self.console.status(''):
            response = self.api.upload_attributes(attributes)

        self.operation_ok()
        logger.debug('Response upload_attributes: %s', response)

        return response

    def upload_faults(self):
        response = self.get_fault_definitions()
        if response:
            data = self._eval_faults(response)
            logger.debug('Faults to send: %s', data)

            self.show_stage(_('Uploading faults...'), stage='faults')
            with self.console.status(''):
                response = self.api.upload_faults(data)

            self.operation_ok()
            logger.debug('Response upload_faults: %s', response)

        return response

    def end_synchronization(self, start_date, consumer=''):
        if not consumer:
            consumer = self.CMD

        self.show_stage(_('Ending synchronization...'), stage='finish')
        with self.console.status(''):
            response = self.api.upload_sync(
                {
                    'id': self._computer_id,
                    'start_date': start_date,
                    'consumer': f'{consumer} {utils.get_mfc_release()}',
                    'pms_status_ok': self._pms_status_ok,
                }
            )

        self.operation_ok()
        logger.debug('Response upload_sync: %s', response)

        return response

    @require_sign_keys
    def cmd_synchronize(self):
        start_date = datetime.now().isoformat()
        self.show_stage(_('Connecting to migasfree server...'), stage='connection')

        available, _retry_after = availability.check_availability(
            self._url_request, self.api.endpoint('upload_sync_availability'), self._computer_id
        )
        if not available:
            msg = _('Server is saturated. Synchronization will be queued and performed via migasfree-agent service.')
            self._show_message(msg)
            logger.warning(msg)
            sys.exit(errno.EAGAIN)

        self.operation_ok()
        self.upload_old_errors()

        with self._sync_execution_context(_('Synchronization')):
            self._execute_path(settings.PRE_SYNC_PATH)
            self.upload_attributes()
            self.upload_faults()

            if self.pms:
                software_before = self.pms.query_all()
                logger.debug('Actual software: %s', software_before)

                software_history = self.software_history(software_before)

                self.create_repositories()
                self.clean_pms_cache()
                self.mandatory_pkgs()
                if self.migas_auto_update_packages is True:
                    self._update_packages()

                self.upload_software(software_before, software_history)

            if self.migas_upload_hardware and self.hardware_capture_is_required():
                self.update_hardware_inventory()

            self.sync_logical_devices()

            self._traits()

            self._events()

            self._execute_path(settings.POST_SYNC_PATH)
            self.upload_execution_errors()
            self.end_synchronization(start_date)
            self.end_of_transmission()
            self.show_stage(_('Completed operations'), stage='finish')

    def _run_sync_step(self, label, action):
        self.show_stage(_('Connecting to migasfree server...'), stage='connection')
        self.operation_ok()
        self.upload_old_errors()
        with self._sync_execution_context(label):
            action()
            self.upload_execution_errors()
            self.end_of_transmission()
            self.show_stage(_('Completed operations'), stage='finish')

    def cmd_attributes(self):
        self._run_sync_step(_('Attributes'), self.upload_attributes)

    def cmd_faults(self):
        self._run_sync_step(_('Faults'), self.upload_faults)

    def cmd_devices(self):
        self._run_sync_step(_('Devices'), self.sync_logical_devices)

    def cmd_hardware(self):
        self._run_sync_step(_('Hardware'), self.update_hardware_inventory)

    def cmd_software(self):
        if self.pms:

            def _sync_software():
                software_before = self.pms.query_all()
                logger.debug('Actual software: %s', software_before)
                software_history = self.software_history(software_before)
                self.upload_software(software_before, software_history)

            self._run_sync_step(_('Software'), _sync_software)

    def _traits(self, show=True):
        traits = self.get_traits()
        if show:
            if getattr(self, '_json', False):
                import sys

                sys.stdout.write(json.dumps({'type': 'traits', 'data': traits}) + '\n')
                sys.stdout.flush()
            else:
                self.console.print(
                    json.dumps(traits, indent=settings.JSON_INDENT, ensure_ascii=False),
                    soft_wrap=True,
                    markup=False,
                )

        content = {}
        if not os.path.islink(settings.TRAITS_FILE) and os.path.isfile(settings.TRAITS_FILE):
            try:
                loaded = json.loads(utils.read_file(settings.TRAITS_FILE))
                if isinstance(loaded, dict):
                    content = loaded
            except (OSError, ValueError):
                content = {}

        before = content.get('after', [])

        content = {'before': before, 'after': traits}

        utils.write_file(settings.TRAITS_FILE, json.dumps(content, indent=settings.JSON_INDENT), mode=0o600)

        return traits

    def _run_events(self, diff):
        self.show_stage(_('Running events...'), stage='software')

        events_root = os.path.abspath(settings.EVENTS_SYNC_PATH)
        sentinel = True
        for key, _value in diff:
            if not isinstance(key, str) or not _VALID_EVENT_KEY_RE.match(key):
                logger.error('Refusing to run event for invalid trait key: %s', key)
                continue

            event = os.path.abspath(os.path.join(events_root, key))
            try:
                common = os.path.commonpath([events_root, event])
            except ValueError:
                common = ''

            if common != events_root or event == events_root or os.path.islink(event):
                logger.error('Refusing to run event outside events directory: %s', event)
                continue

            if os.path.isdir(event):
                for filename in sorted(os.listdir(event)):
                    _file = os.path.join(event, filename)
                    if not self._is_safe_hook_script(_file):
                        continue

                    ret, _output, error = utils.execute([_file], interactive=False)
                    if ret != 0:
                        sentinel = False
                        msg = _('Error running event %s: %s') % (_file, error)
                        self.operation_failed(msg)
                        logger.error(msg)
                        self._write_error(msg)

        if sentinel:
            self.operation_ok()

    def _events(self):
        def to_prefix_dict(traits_list):
            if not isinstance(traits_list, list):
                return {}

            ret = defaultdict(list)

            for item in traits_list:
                if isinstance(item, dict) and 'prefix' in item and 'value' in item:
                    ret[str(item['prefix'])].append(item['value'])

            return dict(ret)

        def to_env(content, prefix):
            ret = ''
            for key, values in content.items():
                if not _VALID_EVENT_KEY_RE.match(str(key)):
                    logger.warning('Skipping invalid trait env key: %s', key)
                    continue
                if len(values) == 1:
                    ret += f'{prefix}{key}={shlex.quote(str(values[0]))}\n'
                else:
                    value = ' '.join(shlex.quote(str(item)) for item in values)
                    ret += f'{prefix}{key}=({value})\n'

            return ret

        # read traits
        if os.path.islink(settings.TRAITS_FILE):
            logger.error('Refusing to read symlinked traits file: %s', settings.TRAITS_FILE)
            return

        try:
            content = json.loads(utils.read_file(settings.TRAITS_FILE))
        except (OSError, ValueError):
            return
        if not isinstance(content, dict):
            return
        before = content.get('before', [])
        after = content.get('after', [])

        before_prefix_value = to_prefix_dict(before)
        after_prefix_value = to_prefix_dict(after)

        # create events environment
        if not self._check_path(settings.EVENTS_SYNC_PATH):
            return

        utils.write_file(
            settings.EVENTS_JSON_FILE,
            json.dumps(
                {
                    'before': before_prefix_value,
                    'after': after_prefix_value,
                },
                indent=settings.JSON_INDENT,
            ),
            mode=0o600,
        )

        utils.write_file(
            settings.EVENTS_ENV_FILE,
            f'{to_env(before_prefix_value, "BEFORE_TRAIT_")}{to_env(after_prefix_value, "TRAIT_")}',
            mode=0o600,
        )

        # calculate diff
        all_keys = sorted(set(before_prefix_value.keys()) | set(after_prefix_value.keys()))
        diff = []
        for key in all_keys:
            if not _VALID_EVENT_KEY_RE.match(str(key)):
                logger.warning('Skipping invalid trait diff key: %s', key)
                continue
            if before_prefix_value.get(key) != after_prefix_value.get(key):
                diff.append((key, {'before': before_prefix_value.get(key), 'after': after_prefix_value.get(key)}))
        if not diff:
            return

        self._run_events(diff)

    def _run_package_action(self, pkg, action):
        self._check_pms()
        self._pms_status_ok = True

        software_before = self.pms.query_all()
        software_history = self.software_history(software_before)

        pkg_label = ' '.join(pkg) if isinstance(pkg, (list, tuple)) else pkg
        is_install = action == 'install'
        stage = 'install' if is_install else 'uninstall'
        msg = _('Installing package: %s') if is_install else _('Removing package: %s')
        ctx_label = _('Package installation') if is_install else _('Package removal')
        err_msg = _('Error installing packages: %s') if is_install else _('Error uninstalling packages: %s')

        self._show_message(msg % pkg_label, stage=stage)
        with self._sync_execution_context(ctx_label):
            if self._json or self._quiet:
                pkg_list = self.pms._normalize_packages(pkg)
                ret, error = self.pms.install_silent(pkg_list) if is_install else self.pms.remove_silent(pkg_list)
                if ret:
                    self.operation_ok()
                else:
                    self._pms_status_ok = False
                    self._report_error(err_msg % error)
            else:
                ret = self.pms.install(pkg) if is_install else self.pms.remove(pkg)
                if not ret:
                    self._pms_status_ok = False
                    self._report_error(err_msg % pkg_label)

            self.upload_software(software_before, software_history)
            self.upload_execution_errors()
            self.end_of_transmission()

        return ret

    def cmd_install_package(self, pkg):
        return self._run_package_action(pkg, 'install')

    def cmd_remove_package(self, pkg):
        return self._run_package_action(pkg, 'remove')

    def _is_migasfree_printer(self, printer_info):
        """Check if printer info follows migasfree format (5 parts separated by __)."""
        return len(printer_info.split('__')) == 5

    def _get_printer_logical_id(self, printer_info):
        """Extract logical_id from migasfree printer info format."""
        return int(printer_info.split('__')[4])

    def _install_device_packages(self, devices):
        """Install required packages for devices. Returns False if installation fails."""
        for device in devices['logical']:
            if (
                'PRINTER' in device
                and 'packages' in device['PRINTER']
                and device['PRINTER']['packages']
                and not self.install_mandatory_packages(device['PRINTER']['packages'])
            ):
                return False
        return True

    def _init_devices_class(self):
        """Initialize device class and validate connection. Returns False on error."""
        self._devices_class_selection()
        if not self.devices_class:
            _msg = _('A class was not detected to manage the devices')
            logger.error(_msg)
            self._write_error(_msg)
            return False

        try:
            self.devices_class.get_connection()
        except RuntimeError:
            self.show_stage(_('Synchronizing logical devices...'), stage='hardware')
            _msg = _('Printer service is not running')
            self.operation_failed(_msg)
            logger.error(_msg)
            self._write_error(_msg)
            return False
        except NameError:
            self.show_stage(_('Synchronizing logical devices...'), stage='hardware')
            _msg = _('Printer service is required. If not, configure Manage_Devices parameter to False.')
            self.operation_failed(_msg)
            logger.error(_msg)
            self._write_error(_msg)
            return False

        return True

    def _build_logical_devices_map(self, devices):
        """Build dictionary of logical devices keyed by id."""
        logical_devices = {}
        for device in devices['logical']:
            if 'PRINTER' in device:
                dev = self.devices_class.load_device(device['PRINTER'])
                logical_devices[int(dev.logical_id)] = copy.deepcopy(dev)
        return logical_devices

    def _sync_existing_printers(self, printers, logical_devices):
        """Sync existing printers: relate to logical devices or remove orphans."""
        for printer in printers:
            printer_info = printers[printer]['printer-info']
            if not self._is_migasfree_printer(printer_info):
                continue

            key = self._get_printer_logical_id(printer_info)
            if key in logical_devices:
                logical_devices[key].printer_name = printer
                logical_devices[key].printer_data = printers[printer]
            else:
                self._remove_orphan_printer(printer)

    def _remove_orphan_printer(self, printer):
        """Remove a printer that is no longer in logical devices."""
        try:
            self._show_message(_('Removing device: %s') % printer)
            self.devices_class.delete(printer)
            self.operation_ok()
            logger.debug('Device removed: %s', printer)
        except RuntimeError:
            self._report_error(_('Error removing device: %s') % printer)

    def _install_changed_devices(self, logical_devices):
        """Install devices that have changed configuration."""
        for _key, value in logical_devices.items():
            if value.driver is None:
                self._report_missing_driver_error(value)
                continue

            if value.is_changed():
                self._install_device(value)

    def _report_missing_driver_error(self, device):
        """Report error for device with missing driver."""
        _msg = _(
            'Error: no driver defined for device %s. '
            'Please, configure capability %s, in the model %s %s, and project %s'
        ) % (
            device.name,
            device.info.split('__')[2],  # capability
            device.info.split('__')[0],  # manufacturer
            device.info.split('__')[1],  # model
            self.migas_project,
        )
        self._report_error(_msg)

    def _install_device(self, device):
        """Install a single device."""
        self._show_message(_('Installing device: %s') % device.name)
        if device.install():
            self.operation_ok()
            logger.debug('Device installed: %s', device.name)
        else:
            self._report_error(_('Error installing device: %s') % device.name)

    def _set_default_printer(self, devices, logical_devices):
        """Set system default printer if specified. Returns False on error."""
        if devices['default'] == 0 or devices['default'] not in logical_devices:
            return True

        device = logical_devices[devices['default']]
        _printer_name = device.name or device.printer_name

        if self.devices_class.get_printer_id(self.devices_class.get_default()) == devices['default']:
            return True  # Already set as default

        try:
            self._show_message(_('Setting default device: %s') % _printer_name)
            self.devices_class.set_default(_printer_name)
            self.operation_ok()
        except RuntimeError:
            self._report_error(_('Error setting default device: %s') % _printer_name)
            return False

        return True

    def sync_logical_devices(self):
        """Synchronize logical devices from server with local printers."""
        devices = self.get_devices()
        if not devices:
            return False

        if not self.migas_manage_devices:
            _msg = _('Assigned device(s) but client does not manage devices')
            logger.error(_msg)
            self._write_error(_msg)
            return False

        if not self._install_device_packages(devices):
            return False

        if not self._init_devices_class():
            return False

        logical_devices = self._build_logical_devices_map(devices)

        try:
            printers = self.devices_class.get_printers()
        except RuntimeError:
            self.show_stage(_('Synchronizing logical devices...'), stage='hardware')
            self._report_error(_('Error getting printers information'))
            return False

        self._sync_existing_printers(printers, logical_devices)
        self._install_changed_devices(logical_devices)

        return self._set_default_printer(devices, logical_devices)

    @require_sign_keys
    def _handle_sync_command(self, args):
        self._check_user_is_root()
        if args.force_upgrade:
            self.migas_auto_update_packages = True

        with lock_file_context(self.CMD, self.LOCK_FILE):
            if args.devices:
                self.cmd_devices()
            elif args.software:
                self.cmd_software()
            elif args.hardware:
                self.cmd_hardware()
            elif args.attributes:
                self.cmd_attributes()
            elif args.faults:
                self.cmd_faults()
            else:
                self.cmd_synchronize()

        if not self._pms_status_ok:
            sys.exit(errno.EPROTO)

    @require_sign_keys
    def _handle_install_command(self, args):
        self._check_user_is_root()
        with lock_file_context(self.CMD, self.LOCK_FILE):
            self.cmd_install_package(args.pkg_install)

        if not self._pms_status_ok:
            sys.exit(errno.EPROTO)

    @require_sign_keys
    def _handle_purge_command(self, args):
        self._check_user_is_root()
        with lock_file_context(self.CMD, self.LOCK_FILE):
            self.cmd_remove_package(args.pkg_purge)

        if not self._pms_status_ok:
            sys.exit(errno.EPROTO)

    def run(self, args=None):
        super().run(args)

        if not self._quiet:
            self._show_running_options()

        if not args or not hasattr(args, 'cmd'):
            self._usage_examples()
            sys.exit(utils.ALL_OK)

        command_handlers = {
            'sync': self._handle_sync_command,
            'install': self._handle_install_command,
            'purge': self._handle_purge_command,
        }

        handler = command_handlers.get(args.cmd)
        if handler:
            handler(args)

        sys.exit(utils.ALL_OK)
