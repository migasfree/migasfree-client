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

import contextlib
import errno
import functools
import getpass
import gettext
import json
import logging
import logging.config
import logging.handlers
import os
import platform
import shutil
import sys
from urllib.parse import urlparse

import requests
from rich.console import Console

from . import mtls, settings, utils
from .mixins.config import ConfigMixin
from .mixins.renderer import RendererMixin
from .network import get_network_info

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeCommand']

_ = gettext.gettext

LOGGING_CONF = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {
            'format': '%(asctime)s - %(levelname)s - %(module)s - %(funcName)s - %(message)s',
            'datefmt': '%Y-%m-%dT%H:%M:%S%z',
        },
    },
    'handlers': {
        'stderr': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
            'stream': 'ext://sys.stderr',
            'level': 'WARNING',
        },
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'level': 'INFO',
            'formatter': 'simple',
            'filename': settings.LOG_FILE,
            'maxBytes': 10_000_000,
            'backupCount': 5,
        },
    },
    'loggers': {
        'root': {
            'level': 'INFO',
            'handlers': [
                'stderr',
                'file',
            ],
        },
    },
}

try:
    logging.config.dictConfig(LOGGING_CONF)
except (OSError, ValueError):
    if 'file' in LOGGING_CONF['handlers']:
        del LOGGING_CONF['handlers']['file']
    if 'file' in LOGGING_CONF['loggers']['root']['handlers']:
        LOGGING_CONF['loggers']['root']['handlers'].remove('file')
    try:
        logging.config.dictConfig(LOGGING_CONF)
        sys.stderr.write(
            _('Warning: Failed to configure the log file (%s). Falling back to console logging.\n') % settings.LOG_FILE
        )
    except (OSError, ValueError):
        sys.stderr.write(_('Failed to configure the log file (%s)\n') % settings.LOG_FILE)
        sys.exit(errno.EACCES)

logger = logging.getLogger('migasfree_client')

# implicit print flush
os.environ['PYTHONUNBUFFERED'] = '1'

sys.stdout = os.fdopen(sys.stdout.fileno(), 'w', 1)
sys.stderr = os.fdopen(sys.stderr.fileno(), 'w', 1)


def set_debug_log_level():
    if 'file' in LOGGING_CONF['handlers']:
        LOGGING_CONF['handlers']['file']['level'] = 'DEBUG'
    LOGGING_CONF['loggers']['root']['level'] = 'DEBUG'
    logging.config.dictConfig(LOGGING_CONF)


def require_sign_keys(method):
    """Decorator to ensure sign keys are valid before method execution."""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if not self._check_sign_keys():
            sys.exit(errno.EPERM)
        return method(self, *args, **kwargs)

    return wrapper


def require_computer_id(method):
    """Decorator to ensure computer_id is set before method execution."""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if not self._computer_id:
            self.get_computer_id()
        return method(self, *args, **kwargs)

    return wrapper


@contextlib.contextmanager
def lock_file_context(cmd, lock_file):
    """Context manager for lock file handling."""
    utils.check_lock_file(cmd, lock_file)
    try:
        yield
    finally:
        utils.release_lock_file(lock_file)


class MigasFreeCommand(RendererMixin, ConfigMixin):
    """
    Interface class
    """

    URLS = {  # noqa: RUF012
        # command API
        'get_server_info': '/api/v1/public/server/info/',
        'get_project_keys': '/api/v1/public/keys/project/',
        'get_repositories_keys': '/api/v1/public/keys/repositories/',
        'get_computer_id': '/api/v1/safe/computers/id/',
        'get_assigned_attributes': '/api/v1/safe/computers/attributes/assigned/',
        'get_cid_attribute': '/api/v1/safe/computers/attributes/cid/',
        'upload_computer': '/api/v1/safe/computers/',
        'upload_eot': '/api/v1/safe/eot/',
        #
        # sync API
        'get_properties': '/api/v1/safe/computers/properties/',
        'get_fault_definitions': '/api/v1/safe/computers/faults/definitions/',
        'get_repositories': '/api/v1/safe/computers/repositories/',
        'get_mandatory_packages': '/api/v1/safe/computers/packages/mandatory/',
        'get_devices': '/api/v1/safe/computers/devices/',
        'get_hardware_required': '/api/v1/safe/computers/hardware/required/',
        'get_traits': '/api/v1/safe/computers/traits/',
        'upload_errors': '/api/v1/safe/computers/errors/',
        'upload_hardware': '/api/v1/safe/computers/hardware/',
        'upload_attributes': '/api/v1/safe/computers/attributes/',
        'upload_faults': '/api/v1/safe/computers/faults/',
        'upload_software': '/api/v1/safe/computers/software/',
        'upload_devices_changes': '/api/v1/safe/computers/devices/changes/',
        'upload_sync': '/api/v1/safe/synchronizations/',
        'upload_sync_availability': '/manager/v1/public/synchronizations/availability/',
        #
        # label API
        'get_label': '/api/v1/safe/computers/label/',
        'get_info': '/api/v1/safe/computers/info/',
        #
        # tags API
        'get_assigned_tags': '/api/v1/safe/computers/tags/assigned/',
        'get_available_tags': '/api/v1/safe/computers/tags/available/',
        'upload_tags': '/api/v1/safe/computers/tags/',
        #
        # upload API
        'get_packager_keys': '/api/v1/public/keys/packager/',
        'upload_package': '/api/v1/safe/packages/',
        'upload_set': '/api/v1/safe/packages/set/',
        'create_repository': '/api/v1/safe/packages/repos/',
        #
        # catalog API
        'get_categories': '/api/v1/safe/catalog/categories/',
        'get_available_apps': '/api/v1/safe/catalog/apps/available/',
        #
        # devices API
        'get_available_devices': '/api/v1/safe/devices/devices/available/',
        'get_logical_devices': '/api/v1/safe/devices/logical/available/',
        'get_capabilities': '/api/v1/safe/devices/capabilities/',
        'assign_logical': '/api/v1/safe/devices/logical/assign/',
        'set_default_logical': '/api/v1/safe/devices/logical/set-default/',
    }

    CMD = 'migasfree'  # /usr/bin/migasfree
    LOCK_FILE = os.path.join(settings.TMP_PATH, f'{CMD}.pid')
    ERROR_FILE = os.path.join(settings.TMP_PATH, f'{CMD}.err')

    PUBLIC_KEY = 'server.pub'
    PRIVATE_KEY = ''

    APP_ICON = os.path.join('apps', 'migasfree.svg')
    SERVER_ICON = os.path.join('apps', 'migasfree-server-network.svg')

    _url_base = None
    _url_request = None

    _debug = False
    _quiet = False

    pms = None
    devices_class = None

    console = Console(log_path=False)
    error_console = Console(stderr=True, log_path=False, style='bright_red', force_terminal=True)

    auto_register_user = ''
    auto_register_password = ''
    auto_register_end_point = URLS['get_project_keys']
    get_key_repositories_end_point = URLS['get_repositories_keys']

    _computer_id = None
    _error_file_descriptor = None
    _mtls_cert = None
    _mtls_key = None
    _ca_cert = None

    @staticmethod
    def _parse_server(raw):
        """Parse scheme, host and port from a Server value.

        Accepted formats:
          - host
          - host:port
          - https://host
          - https://host:port
          - http://host:port

        Returns (protocol, host, port) where port is str or ''.
        Defaults to 'https' when no scheme is provided.
        """

        if '://' not in raw:
            raw = f'https://{raw}'

        parsed = urlparse(raw)
        protocol = parsed.scheme or 'https'
        host = parsed.hostname or ''
        port = str(parsed.port) if parsed.port else ''

        return protocol, host, port

    @staticmethod
    def _migrate_and_merge_legacy_config(raw_server, config_client):
        """Handle legacy Protocol and Port settings (Layer 1 and Layer 2)."""
        # Layer 1: attempt to migrate the config file on disk (requires write access).
        migrated = utils.migrate_legacy_server_config(settings.CONF_FILE)
        if migrated:
            # File was rewritten; re-read the updated server value.
            raw_server = migrated

        # Layer 2: merge legacy Protocol/Port in-memory for env vars or
        # config files that could not be rewritten (e.g., read-only).
        legacy_protocol = os.environ.get('MIGASFREE_CLIENT_PROTOCOL') or config_client.get('protocol')
        legacy_port = os.environ.get('MIGASFREE_CLIENT_PORT') or config_client.get('port')
        if legacy_protocol or legacy_port:
            deprecated = [k for k, v in (('Protocol', legacy_protocol), ('Port', legacy_port)) if v]
            logger.warning(
                'Deprecated config key(s) detected: %s. '
                'Merge them into "Server = <url>" and remove the obsolete keys from %s.',
                ', '.join(deprecated),
                settings.CONF_FILE,
            )
            if '://' not in raw_server and legacy_protocol:
                raw_server = f'{legacy_protocol}://{raw_server}'
            if legacy_port:
                host_part = raw_server.split('://', 1)[-1]
                if f':{legacy_port}' not in host_part:
                    raw_server = f'{raw_server}:{legacy_port}'

        return raw_server

    def __init__(self):
        _config_client = utils.get_config(settings.CONF_FILE, 'client')
        if not isinstance(_config_client, dict):
            _config_client = {}
        self._config_client_raw = _config_client

        self.migas_project = os.environ.get('MIGASFREE_CLIENT_PROJECT', utils.get_mfc_project())

        self.PRIVATE_KEY = f'{self.migas_project}.pri'

        self.migas_computer_name = os.environ.get('MIGASFREE_CLIENT_COMPUTER_NAME', utils.get_mfc_computer_name())

        _raw_server = os.environ.get('MIGASFREE_CLIENT_SERVER', _config_client.get('server', 'localhost'))

        _raw_server = self._migrate_and_merge_legacy_config(_raw_server, _config_client)

        self.migas_protocol, self.migas_server, self.migas_port = self._parse_server(_raw_server)

        self.migas_auto_update_packages = utils.cast_to_bool(
            os.environ.get('MIGASFREE_CLIENT_AUTO_UPDATE_PACKAGES', _config_client.get('auto_update_packages', True)),
            default=True,
        )

        self.migas_manage_devices = utils.cast_to_bool(
            os.environ.get('MIGASFREE_CLIENT_MANAGE_DEVICES', _config_client.get('manage_devices', True)), default=True
        )

        self.migas_upload_hardware = utils.cast_to_bool(
            os.environ.get('MIGASFREE_CLIENT_UPLOAD_HARDWARE', _config_client.get('upload_hardware', True)),
            default=True,
        )

        self.migas_proxy = os.environ.get('MIGASFREE_CLIENT_PROXY', _config_client.get('proxy'))
        self.migas_package_proxy_cache = os.environ.get(
            'MIGASFREE_CLIENT_PACKAGE_PROXY_CACHE', _config_client.get('package_proxy_cache')
        )

        self._debug = utils.cast_to_bool(os.environ.get('MIGASFREE_CLIENT_DEBUG', _config_client.get('debug', False)))
        if self._debug:
            set_debug_log_level()

        self.migas_verify_hostname = utils.cast_to_bool(
            os.environ.get('MIGASFREE_CLIENT_VERIFY_HOSTNAME', _config_client.get('verify_hostname', True)),
            default=True,
        )

        _config_packager = utils.get_config(settings.CONF_FILE, 'packager')
        if not isinstance(_config_packager, dict):
            _config_packager = {}

        self.packager_user = os.environ.get('MIGASFREE_PACKAGER_USER', _config_packager.get('user'))
        self.packager_pwd = os.environ.get('MIGASFREE_PACKAGER_PASSWORD', _config_packager.get('password'))
        self.packager_project = os.environ.get('MIGASFREE_PACKAGER_PROJECT', _config_packager.get('project'))
        self.packager_store = os.environ.get('MIGASFREE_PACKAGER_STORE', _config_packager.get('store'))

        self._server_info = {}

        # http://www.lightbird.net/py-by-example/logging.html
        logger.info('*' * 20)
        logger.info('%s in execution', self.CMD)
        logger.info('Config file: %s', settings.CONF_FILE)
        logger.debug('Config client: %s', _config_client)
        logger.debug('Config packager: %s', _config_packager)

    def _check_sign_keys(self, get_computer_id=True):
        keys_path = self._get_keys_path()

        paths = {
            'private': os.path.join(keys_path, self.PRIVATE_KEY),
            'public': os.path.join(keys_path, self.PUBLIC_KEY),
        }

        all_keys_exist = all(os.path.isfile(path) for path in paths.values())

        if not all_keys_exist:
            missing_keys = [key for key, path in paths.items() if not os.path.isfile(path)]
            logger.info('Security keys are not present: %s', ', '.join(missing_keys))
            self._auto_register()
            all_keys_exist = all(os.path.isfile(path) for path in paths.values())

        if all_keys_exist:
            if not all(os.access(path, os.R_OK) for path in paths.values()):
                msg = _(
                    'Permission denied reading security keys. You must run this command with administrative privileges (root/sudo).'
                )
                self.operation_failed(msg)
                logger.error(msg)
                return False

            if get_computer_id and not self._computer_id:
                self.get_computer_id()

            return True

        return False

    def _auto_register(self):
        self._show_message(_('Autoregistering computer...'))

        if self._save_sign_keys(self.auto_register_user, self.auto_register_password):
            self._computer_id = self._save_computer(self.auto_register_user, self.auto_register_password)
            return self._computer_id != 0

        return False

    def _handle_keys_error(self, response, exit_on_error):
        """Handle error response from keys API call. Returns True if error was handled."""
        if not (isinstance(response, dict) and 'error' in response):
            return False

        error = response['error']
        if isinstance(error, dict) and 'code' in error:
            error_info = error['info']
            if error['code'] == requests.codes.not_found:
                error_info = _(
                    'Project "{}" not found on server. '
                    'You must create it or review the "Project" parameter '
                    'in the configuration file.'
                ).format(self.migas_project)
            self.operation_failed(error_info)
            logger.error(error_info)
            if exit_on_error:
                sys.exit(error['code'])
        else:
            self.operation_failed(error)
            logger.error(error)
            if exit_on_error:
                sys.exit(errno.EPERM)

        return True

    def _get_key_filename(self, original_name):
        """Map server key filename to local key filename."""
        key_mapping = {
            'migasfree-server.pub': self.PUBLIC_KEY,
            'migasfree-client.pri': self.PRIVATE_KEY,
            'migasfree-packager.pri': self.PRIVATE_KEY,
        }
        return key_mapping.get(original_name, original_name)

    def _write_key_file(self, filename, content):
        """Write a key file and handle errors."""
        path_file = os.path.join(self._get_keys_path(), filename)
        logger.debug('Trying writing file: %s', path_file)

        mode = 0o600 if filename.endswith('.pri') else None
        if utils.write_file(path_file, str(content), mode=mode):
            self.console.print(_('Key %s created!') % path_file)
            return True

        msg = _('Error writing key file')
        self.operation_failed(msg)
        logger.error(msg)
        sys.exit(errno.ENOENT)

    def _save_sign_keys(self, user, password):
        exit_on_error = user != self.auto_register_user

        response = self._url_request.run(
            url=self.api_endpoint(self.auto_register_end_point),
            data={
                'username': user,
                'password': password,
                'project': self.migas_project,
                'platform': platform.system(),
                'pms': str(self.pms),
                'architecture': self.pms.get_system_architecture() if self.pms else '',
            },
            safe=False,
            exit_on_error=exit_on_error,
            debug=self._debug,
        )
        logger.debug('Response _save_sign_keys: %s', response)

        if self._handle_keys_error(response, exit_on_error):
            return False

        if not self._check_path(self._get_keys_path()):
            sys.exit(errno.ENOTDIR)

        for original_name, content in list(response.items()):
            filename = self._get_key_filename(original_name)
            self._write_key_file(filename, content)

        return True

    def cmd_register_computer(self, user=None, pwd=None, assume_yes=False):
        if not assume_yes:
            carry_on = utils.query_yes_no(_('Have you check config options in this machine (%s)?') % settings.CONF_FILE)
            if carry_on == 'no':
                msg = _('Check %s file and register again') % settings.CONF_FILE
                self.operation_failed(msg)
                sys.exit(errno.EAGAIN)

        if not self._auto_register():
            if (not user or not pwd) and utils.is_linux():
                with contextlib.suppress(Exception):
                    sys.stdin = open('/dev/tty')  # noqa: SIM115

            if not user:
                user = input('{}: '.format(_('User to register computer at server')))

            if not user:
                self.operation_failed(_('Empty user. Exiting %s.') % self.CMD)
                logger.info('Empty user in register computer option')
                sys.exit(errno.EAGAIN)

            if not pwd:
                pwd = getpass.getpass('{}: '.format(_('Password')))

            self._show_message(_('Registering computer...'))
            self._save_sign_keys(user, pwd)
            self._save_computer(user, pwd)

        self.operation_ok(_('Computer registered at server'))

        self._show_message(_('Fetching mTLS certificates...'))
        self._fetch_mtls_certificates()

    def _save_computer(self, user, password):
        response = self._url_request.run(
            url=self.api_endpoint(self.URLS['upload_computer']),
            data={
                'uuid': utils.get_hardware_uuid(),
                'name': self.migas_computer_name,
                'ip_address': get_network_info()['ip'],
                'username': user,
                'password': password,
            },
            exit_on_error=False,
            debug=self._debug,
        )
        logger.debug('Response _save_computer: %s', response)

        if isinstance(response, dict) and 'error' in response:
            if response['error']['code'] == requests.codes.unauthorized:
                self.operation_failed(
                    '{} ({})'.format(response['error']['info'], _('You must register the computer with a valid user'))
                )
                sys.exit(errno.EPERM)

            if response['error']['code'] == requests.codes.not_found:
                self.operation_failed(
                    _(
                        'Project "{}" not found on server. '
                        'You must create it or review the "Project" parameter '
                        'in the configuration file.'
                    ).format(self.migas_project)
                )
                sys.exit(errno.ENODATA)

            self.operation_failed(response['error']['info'])

        return response.get('id', 0)  # computer ID

    def get_server_info(self):
        response = self._url_request.run(
            url=self.api_endpoint(self.URLS['get_server_info']), safe=False, exit_on_error=False, debug=self._debug
        )
        logger.debug('Response get_server_info: %s', response)

        if isinstance(response, dict):
            self._server_info = response

    def get_computer_id(self):
        if not os.path.isfile(os.path.join(self._get_keys_path(), self.PRIVATE_KEY)):
            return 0

        if not self._url_base:
            self._init_command()

        if self._computer_id:
            return self._computer_id

        response = self._url_request.run(
            url=self.api_endpoint(self.URLS['get_computer_id']),
            data={'uuid': utils.get_hardware_uuid(), 'name': self.migas_computer_name},
            exit_on_error=False,
            debug=self._debug,
        )
        logger.debug('Response get_computer_id: %s', response)

        if isinstance(response, dict) and 'error' in response:
            if response['error']['code'] == requests.codes.not_found:
                response = self._save_computer(self.auto_register_user, self.auto_register_password)
            else:
                self.operation_failed(
                    '{} ({})'.format(response['error']['info'], _('Review keys or register computer again'))
                )
                sys.exit(errno.ENODATA)

        self._computer_id = response
        return self._computer_id

    def end_of_transmission(self):
        if not self._computer_id:
            self.get_computer_id()

        response = self._url_request.run(
            url=self.api_endpoint(self.URLS['upload_eot']),
            data={
                'id': self._computer_id,
            },
            debug=self._debug,
        )
        logger.debug('Response end_of_transmission: %s', response)

    def _handle_response(self, response, success_msg=True):
        """Handle API response with standard error checking."""
        if 'error' in response:
            self.operation_failed(response['error']['info'])
            sys.exit(errno.ENODATA)
        if success_msg:
            self.operation_ok()
        return response

    def _handle_response_with_default(self, response, default=None):
        """Handle API response returning default on not_found error."""
        if 'error' in response:
            if response['error']['code'] == requests.codes.not_found:
                self.operation_ok()
                return default
            self.operation_failed(response['error']['info'])
            sys.exit(errno.ENODATA)
        self.operation_ok()
        return response

    def _api_call(
        self,
        url_key,
        data=None,
        exit_on_error=True,
        log_name=None,
        safe=True,
        keys=None,
        upload_files=None,
        message=None,
    ):
        """Make API call with console status and logging."""
        if message:
            self._show_message(message)

        if safe and keys is None:
            keys = {
                'private': os.path.join(self._get_keys_path(), self.PRIVATE_KEY),
                'public': os.path.join(self._get_keys_path(), self.PUBLIC_KEY),
            }

        with self.console.status(''):
            response = self._url_request.run(
                url=self.api_endpoint(self.URLS[url_key]),
                data=data or {},
                debug=self._debug,
                exit_on_error=exit_on_error,
                safe=safe,
                keys=keys,
                upload_files=upload_files,
            )
        logger.debug('Response %s: %s', log_name or url_key, response)
        if self._debug:
            self.error_console.log('Response:', response)

        return response

    def cmd_version(self, args=None):
        if hasattr(args, 'quiet') and args.quiet:
            self.console.print(utils.get_mfc_release())
        else:
            self._show_config_options()

        sys.exit(utils.ALL_OK)

    def cmd_network(self, args=None):
        net_info = get_network_info()

        if getattr(args, 'json', False):
            ret = {
                'network': net_info.get('net', ''),
                'mask': net_info.get('netmask', ''),
                'ip_address': net_info.get('ip', ''),
            }
            self.console.print(json.dumps(ret))
        else:
            self.console.print(_('Network Configuration:'))
            self.console.print(f'  {_("IP Address")}: {net_info.get("ip", "")}')
            self.console.print(f'  {_("Netmask")}:    {net_info.get("netmask", "")}')
            self.console.print(f'  {_("Network")}:    {net_info.get("net", "")}')

        sys.exit(utils.ALL_OK)

    def cmd_remove_keys(self, args=None):
        self._check_user_is_root()
        is_all = getattr(args, 'all', False)
        is_debug = getattr(args, 'debug', False)
        is_quiet = getattr(args, 'quiet', True)

        keys_path = settings.KEYS_PATH if is_all else self._get_keys_path()

        if is_debug:
            logger.debug(_('Trying to remove %s directory') % keys_path)

        try:
            shutil.rmtree(keys_path)
        except shutil.Error:
            if not is_quiet:
                self.console.print(_('An error occurred while deleting directory %s') % keys_path)
            sys.exit(errno.EPERM)
        except FileNotFoundError:
            if not is_quiet:
                self.console.print(_('No such directory %s') % keys_path)
            sys.exit(errno.EACCES)

        if not is_quiet:
            self.console.print(_('Directory %s has been removed') % keys_path)

        sys.exit(utils.ALL_OK)

    def cmd_import_mtls(self, cert_file, server=None):
        """Import mTLS certificate from tar file."""
        self._check_user_is_root()
        self._show_message(_('Importing mTLS certificate...'))

        target_server = server or self.migas_server
        result = mtls.import_mtls_certificate(cert_file, target_server)

        if result['success']:
            self.operation_ok(result['message'])
            sys.exit(utils.ALL_OK)
        else:
            self.operation_failed(result['message'])
            sys.exit(errno.EPERM)

    def run(self, args=None, init_command=True, show_config=True):
        if getattr(args, 'json', False) is True:
            self._json = True
            self._quiet = True
            settings.JSON_OUTPUT = True

        if init_command:
            self._init_command()

        if hasattr(args, 'debug') and args.debug:
            self._debug = True
            set_debug_log_level()

        if hasattr(args, 'quiet') and args.quiet:
            self._quiet = True

        if show_config and not self._quiet:
            self._show_config_options()
