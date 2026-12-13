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
import gettext
import logging
import logging.config
import logging.handlers
import os
import platform
import ssl
import sys
from urllib.parse import urljoin, urlparse

import requests
from rich.console import Console

from . import mtls, settings, utils
from .api import MigasApiClient
from .devices import Printer, get_available_devices_classes
from .network import get_network_info
from .pms import Pms, get_available_pms
from .services.renderer import ConsoleRenderer
from .url_request import UrlRequest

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
            'class': 'migasfree_client.command.SecureRotatingFileHandler',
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

_LOGGING_CONFIGURED = False


class SecureRotatingFileHandler(logging.handlers.RotatingFileHandler):
    """RotatingFileHandler that enforces restrictive permissions on log creation and rollover."""

    def _apply_permissions(self):
        if utils.is_linux() and os.path.isfile(self.baseFilename):
            with contextlib.suppress(OSError):
                os.chmod(self.baseFilename, 0o600)
        elif utils.is_windows() and utils.is_root_user() and os.path.isfile(self.baseFilename):
            utils.restrict_windows_acl(self.baseFilename, is_dir=False, allow_users_read=False)

    def _open(self):
        stream = super()._open()
        self._apply_permissions()
        return stream

    def doRollover(self):  # noqa: N802
        super().doRollover()
        self._apply_permissions()


def configure_logging():
    """Configure logging once without import-time side effects."""
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return

    log_file = settings.LOG_FILE
    if 'file' in LOGGING_CONF['handlers']:
        LOGGING_CONF['handlers']['file']['filename'] = log_file

    try:
        log_dir = os.path.dirname(log_file)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, mode=0o700, exist_ok=True)

        if utils.is_linux():
            if log_dir and log_dir.startswith('/tmp/'):
                if os.path.islink(log_dir) or os.lstat(log_dir).st_uid != os.geteuid():
                    raise OSError('Insecure temporary log directory')
                with contextlib.suppress(OSError):
                    os.chmod(log_dir, 0o700)

            if os.path.lexists(log_file) and (os.path.islink(log_file) or os.lstat(log_file).st_uid != os.geteuid()):
                raise OSError('Insecure log file')

        logging.config.dictConfig(LOGGING_CONF)

        if utils.is_linux() and os.path.isfile(log_file):
            with contextlib.suppress(OSError):
                os.chmod(log_file, 0o600)
        elif utils.is_windows() and utils.is_root_user() and os.path.isfile(log_file):
            utils.restrict_windows_acl(log_file, is_dir=False, allow_users_read=False)
    except (OSError, ValueError):
        if 'file' in LOGGING_CONF['handlers']:
            del LOGGING_CONF['handlers']['file']
        if 'file' in LOGGING_CONF['loggers']['root']['handlers']:
            LOGGING_CONF['loggers']['root']['handlers'].remove('file')
        try:
            logging.config.dictConfig(LOGGING_CONF)
            sys.stderr.write(
                _('Warning: Failed to configure the log file (%s). Falling back to console logging.\n') % log_file
            )
        except (OSError, ValueError):
            sys.stderr.write(_('Failed to configure the log file (%s)\n') % log_file)

    _LOGGING_CONFIGURED = True


logger = logging.getLogger('migasfree_client')

# implicit print flush
os.environ['PYTHONUNBUFFERED'] = '1'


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


class MigasFreeCommand:
    """
    Interface class
    """

    URLS = MigasApiClient.URLS

    CMD = 'migasfree'  # /usr/bin/migasfree
    LOCK_FILE = os.path.join(settings.TMP_PATH, f'{CMD}.pid')
    ERROR_FILE = os.path.join(settings.TMP_PATH, f'{CMD}.err')

    PUBLIC_KEY = 'server.pub'
    PRIVATE_KEY = ''

    _url_base = None
    _url_request = None
    _api = None

    _debug = False
    _quiet = False
    _json = False

    pms = None
    devices_class = None

    console = Console(log_path=False)
    error_console = Console(stderr=True, log_path=False, style='bright_red')

    auto_register_user = ''
    auto_register_password = ''

    _computer_id = None
    migas_ssl_cert = False
    _mtls_cert = None
    _mtls_key = None
    _ca_cert = None
    _renderer = None

    @property
    def renderer(self):
        if self._renderer is None:
            self._renderer = ConsoleRenderer(
                console=getattr(self, 'console', None),
                error_console=getattr(self, 'error_console', None),
                error_file=getattr(self, 'ERROR_FILE', None),
                json_mode=getattr(self, '_json', False),
            )
        else:
            if getattr(self, 'console', None) is not None:
                self._renderer.console = self.console
            if getattr(self, 'error_console', None) is not None:
                self._renderer.error_console = self.error_console
            if getattr(self, '_json', False) != self._renderer.json_mode:
                self._renderer.json_mode = getattr(self, '_json', False)
        return self._renderer

    @renderer.setter
    def renderer(self, value):
        self._renderer = value

    @property
    def api(self):
        if self._api is None or (self._url_request is not None and self._api.transport is not self._url_request):
            keys = None
            if hasattr(self, '_get_keys_path'):
                keys_path = self._get_keys_path()
                keys = {
                    'private': os.path.join(keys_path, self.PRIVATE_KEY),
                    'public': os.path.join(keys_path, self.PUBLIC_KEY),
                }
            self._api = MigasApiClient(
                base_url=getattr(self, '_url_base', '') or '',
                project=getattr(self, 'migas_project', ''),
                url_request=self._url_request,
                keys=keys,
                debug=getattr(self, '_debug', False),
            )
        elif hasattr(self, '_url_base') and self._url_base:
            self._api.base_url = self._url_base.rstrip('/')
        return self._api

    @api.setter
    def api(self, value):
        self._api = value
        if value is not None and hasattr(value, 'transport'):
            self._url_request = value.transport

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

    def __init__(self):
        configure_logging()
        _config_client = utils.get_config(settings.CONF_FILE, 'client')
        if not isinstance(_config_client, dict):
            _config_client = {}
        self._config_client_raw = _config_client

        self.migas_project = os.environ.get('MIGASFREE_CLIENT_PROJECT', utils.get_mfc_project())

        safe_project = utils.sanitize_path(self.migas_project).replace('/', '_') or 'default'
        self.PRIVATE_KEY = f'{safe_project}.pri'

        self.migas_computer_name = os.environ.get('MIGASFREE_CLIENT_COMPUTER_NAME', utils.get_mfc_computer_name())

        _raw_server = os.environ.get('MIGASFREE_CLIENT_SERVER', _config_client.get('server', 'localhost'))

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
        logger.debug('Config client: %s', utils.redact_sensitive_data(_config_client))
        logger.debug('Config packager: %s', utils.redact_sensitive_data(_config_packager))

    @staticmethod
    def _resolve_password(args, allow_prompt=False):
        """Resolve password from --password-stdin, legacy -p flag, or interactive TTY prompt."""
        if getattr(args, 'password_stdin', False) is True:
            return sys.stdin.readline().rstrip('\r\n')

        password = getattr(args, 'password', None)
        if password is not None:
            logger.warning(
                'Passing passwords via CLI flags (-p/--password) exposes them in process listings; '
                'prefer --password-stdin'
            )
            return password

        if allow_prompt and sys.stdin.isatty():
            import getpass

            return getpass.getpass('{}: '.format(_('Password')))

        return None

    # Renderer delegation methods
    def show_stage(self, msg, stage=None):
        self.renderer.show_stage(msg, stage=stage)

    def _show_message(self, msg, stage=None):
        self.renderer.show_message(msg, stage=stage)

    def _show_config_options(self):
        raw_config = getattr(self, '_config_client_raw', {})
        config_options = [
            (_('Project'), getattr(self, 'migas_project', ''), 'MIGASFREE_CLIENT_PROJECT', 'project', True, raw_config),
            (
                _('Server'),
                getattr(self, '_url_base', '') or getattr(self, 'migas_server', ''),
                'MIGASFREE_CLIENT_SERVER',
                'server',
                True,
                raw_config,
            ),
            (
                _('Auto update packages'),
                getattr(self, 'migas_auto_update_packages', True),
                'MIGASFREE_CLIENT_AUTO_UPDATE_PACKAGES',
                'auto_update_packages',
                True,
                raw_config,
            ),
            (
                _('Manage devices'),
                getattr(self, 'migas_manage_devices', True),
                'MIGASFREE_CLIENT_MANAGE_DEVICES',
                'manage_devices',
                True,
                raw_config,
            ),
            (
                _('Upload hardware'),
                getattr(self, 'migas_upload_hardware', True),
                'MIGASFREE_CLIENT_UPLOAD_HARDWARE',
                'upload_hardware',
                True,
                raw_config,
            ),
            (_('Proxy'), getattr(self, 'migas_proxy', ''), 'MIGASFREE_CLIENT_PROXY', 'proxy', True, raw_config),
            (
                _('Package Proxy Cache'),
                getattr(self, 'migas_package_proxy_cache', ''),
                'MIGASFREE_CLIENT_PACKAGE_PROXY_CACHE',
                'package_proxy_cache',
                True,
                raw_config,
            ),
            (_('Debug'), getattr(self, '_debug', False), 'MIGASFREE_CLIENT_DEBUG', 'debug', True, raw_config),
            (
                _('Verify hostname'),
                getattr(self, 'migas_verify_hostname', True),
                'MIGASFREE_CLIENT_VERIFY_HOSTNAME',
                'verify_hostname',
                True,
                raw_config,
            ),
            (
                _('Computer name'),
                getattr(self, 'migas_computer_name', ''),
                'MIGASFREE_CLIENT_COMPUTER_NAME',
                'computer_name',
                True,
                raw_config,
            ),
        ]
        self.renderer.show_config_options(config_options)

    def _show_running_options(self):
        arch = self.pms.get_system_architecture() if getattr(self, 'pms', None) else None
        server_info = getattr(self, '_server_info', {}) or {}
        self.renderer.show_running_options(
            server_version=server_info.get('version', _('None')),
            ssl_cert=getattr(self, 'migas_ssl_cert', None),
            pms=getattr(self, 'pms', None),
            architecture=arch,
        )

    def _write_error(self, msg, append=False):
        self.renderer.write_error(msg, append=append)

    def _usage_examples(self):
        raise NotImplementedError

    def operation_ok(self, info=''):
        self.renderer.operation_ok(info)

    def operation_failed(self, info=''):
        self.renderer.operation_failed(info)

    def _report_error(self, msg):
        self.renderer.report_error(msg)

    # Configuration and network setup methods
    def _ssl_cert(self):
        self.migas_ssl_cert = False
        if self.migas_protocol == 'https':
            port = self.migas_port if self.migas_port else 443

            try:
                cert = ssl.get_server_certificate((self.migas_server, port))
                if utils.write_file(settings.CERT_FILE, cert):
                    self.migas_ssl_cert = settings.CERT_FILE
            except ssl.SSLError:
                if os.path.isfile(settings.CERT_FILE):
                    self.migas_ssl_cert = settings.CERT_FILE
            except OSError as e:
                _msg = _('Error getting server certificate: %s') % e
                self.operation_failed(_msg)
                sys.exit(errno.ECONNREFUSED)

    def _get_keys_path(self):
        safe_server = utils.sanitize_path(self.migas_server) or 'localhost'
        return os.path.join(settings.KEYS_PATH, safe_server)

    def _init_url_base(self):
        self._url_base = '{}://{}{}'.format(
            self.migas_protocol, self.migas_server, f':{self.migas_port}' if self.migas_port else ''
        )

    def _init_mtls(self):
        """Initialize mTLS certificate paths, fetching from server if needed."""
        self._mtls_cert, self._mtls_key, self._ca_cert = mtls.get_mtls_credentials(self.migas_server)

        if self._mtls_cert and self._mtls_key:
            self._update_ca_certificate()
            self._enable_mtls()
            return

        self._fetch_mtls_from_server()

    def _update_ca_certificate(self):
        """Check and update CA certificate from server."""
        logger.info('Checking CA certificate...')
        ca_result = mtls.download_ca_certificate(self._url_base, self.migas_server)

        if ca_result['success']:
            self._ca_cert = ca_result['ca_file']
            if ca_result.get('updated'):
                logger.info('CA certificate updated')
        elif not ca_result.get('not_available'):
            logger.warning('Failed to download CA certificate: %s', ca_result['message'])

    def _enable_mtls(self):
        """Enable mTLS mode: force https protocol and update URL base."""
        self.migas_protocol = 'https'
        self._init_url_base()
        logger.info('mTLS enabled, protocol: https')

    def _fetch_mtls_from_server(self, verbose=False, username=None, password=None):
        """Attempt to fetch mTLS (and CA) certificates from server."""
        logger.info('Attempting to fetch mTLS credentials from server...')

        url_request = UrlRequest(
            debug=self._debug,
            proxy=self.migas_proxy,
            cert=self.migas_ssl_cert,
            verify_hostname=getattr(self, 'migas_verify_hostname', True),
        )

        result = mtls.fetch_and_install_mtls_certificate(
            url_request=url_request,
            server=self.migas_server,
            server_url=self._url_base,
            uuid=utils.get_hardware_uuid(),
            project_name=self.migas_project,
            username=username,
            password=password,
        )

        if result['success']:
            self._mtls_cert, self._mtls_key, self._ca_cert = mtls.get_mtls_credentials(self.migas_server)
            self._enable_mtls()
            logger.info('mTLS credentials installed successfully')
            if verbose:
                self.operation_ok(_('mTLS certificates downloaded'))
        elif result.get('not_available'):
            logger.info('mTLS endpoint not available')
        elif verbose:
            self.operation_failed(_('Failed to download mTLS certificates: %s') % result['message'])
        else:
            logger.warning('Failed to fetch mTLS credentials: %s', result['message'])

    def _init_url_request(self):
        keys_path = self._get_keys_path()
        keys = {
            'private': os.path.join(keys_path, self.PRIVATE_KEY),
            'public': os.path.join(keys_path, self.PUBLIC_KEY),
        }
        self._url_request = UrlRequest(
            debug=self._debug,
            proxy=self.migas_proxy,
            project=self.migas_project,
            keys=keys,
            cert=self.migas_ssl_cert,
            mtls_cert=self._mtls_cert,
            mtls_key=self._mtls_key,
            ca_cert=self._ca_cert,
            verify_hostname=getattr(self, 'migas_verify_hostname', True),
        )
        self.api = MigasApiClient(
            base_url=getattr(self, '_url_base', '') or '',
            project=self.migas_project,
            url_request=self._url_request,
            keys=keys,
            debug=self._debug,
        )

    def _fetch_mtls_certificates(self, username=None, password=None):
        """Fetch mTLS and CA certificates from server with CLI status feedback."""
        self._fetch_mtls_from_server(verbose=True, username=username, password=password)

    def _init_command(self):
        self._ssl_cert()
        self._init_url_base()
        self._init_mtls()
        self.pms_selection()
        self._init_url_request()
        self.get_server_info()

    def api_protocol(self):
        return self.migas_protocol

    def api_endpoint(self, path):
        if hasattr(self, 'api') and self.api:
            return self.api.endpoint(path)
        return urljoin(self._url_base, path)

    def _check_path(self, path):
        if not os.path.isdir(path):
            try:
                os.makedirs(path, mode=0o755, exist_ok=True)
            except OSError:
                _msg = _('Error creating %s directory') % path
                self.operation_failed(_msg)
                logger.error(_msg)
                return False

        if utils.is_windows() and utils.is_root_user():
            utils.restrict_windows_acl(path, is_dir=True, allow_users_read=False)

        return True

    @staticmethod
    def _is_safe_hook_script(file_path):
        filename = os.path.basename(file_path)
        if filename.startswith('.'):
            return False

        if os.path.islink(file_path) or not os.path.isfile(file_path):
            return False

        if utils.is_linux():
            if not os.access(file_path, os.X_OK):
                logger.warning('Skipping non-executable hook script: %s', file_path)
                return False

            try:
                st = os.lstat(file_path)
            except OSError:
                return False

            if st.st_mode & 0o002:
                logger.error('Refusing to run world-writable hook script: %s', file_path)
                return False

            if os.geteuid() == 0 and st.st_uid != 0:
                logger.error('Refusing to run non-root-owned hook script: %s (uid=%s)', file_path, st.st_uid)
                return False
        elif utils.is_windows() and os.path.splitext(filename)[1].lower() not in ('.exe', '.bat', '.cmd'):
            logger.warning('Skipping unsupported hook file on Windows: %s', file_path)
            return False

        return True

    def _execute_path(self, path):
        if not self._check_path(path) or os.path.islink(path):
            return

        files = os.listdir(path)
        for file_ in sorted(files):
            file_path = os.path.join(path, file_)
            if not self._is_safe_hook_script(file_path):
                continue

            self._show_message(_('Running command %s...') % file_)
            _ret, _output, _error = utils.execute([file_path], verbose=True, interactive=False)
            if _ret == 0:
                self.operation_ok()
            else:
                _msg = _('Command %s failed: %s') % (file_, _error)
                self.operation_failed(_msg)
                logger.error(_msg)
                self._write_error(_msg)

    def _check_user_is_root(self):
        if not utils.is_root_user():
            self.operation_failed(_('User has insufficient privileges to execute this command'))
            sys.exit(errno.EACCES)

    @staticmethod
    def _search_pms():
        cmd_to_find = 'command -v'
        if utils.is_windows():
            cmd_to_find = 'where'

        for item in get_available_pms():
            cmd = f'{cmd_to_find} {item[0]}'
            ret, _, _ = utils.execute(cmd, interactive=False)
            if ret == 0:
                return item[1]

        return None

    def pms_selection(self):
        pms_info = self._search_pms()
        logger.debug('PMS info: %s', pms_info)
        if not pms_info:
            return

        self.pms = Pms.factory(pms_info)()

    def _devices_class_selection(self):
        _class = None
        for item in get_available_devices_classes():
            _class = Printer.factory(item[1])(self.migas_server)
            if (
                (_class.platform == 'win32' and utils.is_windows())
                or (_class.platform == 'linux' and utils.is_linux())
                or _class.platform == sys.platform
            ):
                self.devices_class = _class
                return

    def _check_pms(self):
        if not self.pms:
            msg = _('Any PMS was not found. Cannot continue.')
            self.operation_failed(msg)
            logger.critical(msg)
            sys.exit(errno.EINPROGRESS)

    def _check_sign_keys(self, get_computer_id=True):
        keys_path = self._get_keys_path()

        paths = {
            'private': os.path.join(keys_path, self.PRIVATE_KEY),
            'public': os.path.join(keys_path, self.PUBLIC_KEY),
        }

        def _is_valid_key_file(path):
            try:
                return not os.path.islink(path) and os.path.isfile(path) and os.path.getsize(path) > 0
            except OSError:
                return False

        all_keys_exist = all(_is_valid_key_file(path) for path in paths.values())

        if not all_keys_exist:
            missing_keys = [key for key, path in paths.items() if not _is_valid_key_file(path)]
            logger.info('Security keys are not present: %s', ', '.join(missing_keys))
            self._auto_register()
            all_keys_exist = all(_is_valid_key_file(path) for path in paths.values())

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
        """Map server key filename to local key filename using a strict allowlist."""
        key_mapping = {
            'migasfree-server.pub': self.PUBLIC_KEY,
            'migasfree-client.pri': self.PRIVATE_KEY,
            'migasfree-packager.pri': self.PRIVATE_KEY,
        }
        return key_mapping.get(original_name)

    def _write_key_file(self, filename, content):
        """Write a key file inside the server keys directory and handle errors."""
        if (
            not filename
            or filename.startswith('.')
            or os.path.basename(filename) != filename
            or '/' in filename
            or '\\' in filename
            or '..' in filename
        ):
            msg = _('Error writing key file')
            self.operation_failed(msg)
            logger.error('Refusing to write invalid key filename: %s', filename)
            sys.exit(errno.EINVAL)

        keys_dir = os.path.abspath(self._get_keys_path())
        path_file = os.path.abspath(os.path.join(keys_dir, filename))
        try:
            common = os.path.commonpath([keys_dir, path_file])
        except ValueError:
            common = ''

        if common != keys_dir or path_file == keys_dir:
            msg = _('Error writing key file')
            self.operation_failed(msg)
            logger.error('Refusing to write key outside keys directory: %s', path_file)
            sys.exit(errno.EINVAL)

        logger.debug('Trying writing file: %s', path_file)

        mode = 0o600 if filename.endswith('.pri') else None
        if utils.write_file(path_file, str(content), mode=mode):
            if not self._quiet:
                self.console.print(_('Key %s created!') % path_file)
            return True

        msg = _('Error writing key file')
        self.operation_failed(msg)
        logger.error(msg)
        sys.exit(errno.ENOENT)

    def _fetch_sign_keys(self, user, password, exit_on_error):
        return self.api.get_project_keys(
            username=user,
            password=password,
            project=self.migas_project,
            platform=platform.system(),
            pms=str(self.pms),
            architecture=self.pms.get_system_architecture() if self.pms else '',
            exit_on_error=exit_on_error,
        )

    def _save_sign_keys(self, user, password):
        exit_on_error = user != self.auto_register_user

        response = self._fetch_sign_keys(user, password, exit_on_error)
        if not isinstance(response, dict):
            msg = _('Error writing key file')
            self.operation_failed(msg)
            logger.error('Unexpected key response type: %s', type(response).__name__)
            if exit_on_error:
                sys.exit(errno.EBADMSG)
            return False

        logger.debug('Response _save_sign_keys keys: %s', list(response.keys()))

        if self._handle_keys_error(response, exit_on_error):
            return False

        if not self._check_path(self._get_keys_path()):
            sys.exit(errno.ENOTDIR)

        wrote_keys = set()
        for original_name, content in list(response.items()):
            filename = self._get_key_filename(original_name)
            if not filename:
                logger.warning('Ignoring unexpected key entry from server: %s', original_name)
                continue
            if not isinstance(content, str) or not content.strip():
                logger.warning('Ignoring empty or invalid key content for: %s', original_name)
                continue
            self._write_key_file(filename, content)
            wrote_keys.add(filename)

        expected_keys = {self.PUBLIC_KEY, self.PRIVATE_KEY}
        if not expected_keys.issubset(wrote_keys):
            missing = sorted(expected_keys - wrote_keys)
            msg = _('Error writing key file')
            self.operation_failed(msg)
            logger.error('Missing expected keys in server response: %s', ', '.join(missing))
            if exit_on_error:
                sys.exit(errno.EBADMSG)
            return False

        return True

    def _save_computer(self, user, password):
        response = self.api.save_computer(
            uuid=utils.get_hardware_uuid(),
            computer_name=self.migas_computer_name,
            ip_address=get_network_info().get('ip', ''),
            username=user,
            password=password,
            exit_on_error=False,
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
        response = self.api.get_server_info(exit_on_error=False)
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

        response = self.api.get_computer_id(
            uuid=utils.get_hardware_uuid(),
            computer_name=self.migas_computer_name,
            exit_on_error=False,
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

        response = self.api.end_of_transmission(
            computer_id=self._computer_id,
            exit_on_error=False,
        )
        logger.debug('Response end_of_transmission: %s', response)

    def _handle_response(self, response, success_msg=True):
        """Handle API response with standard error checking."""
        if isinstance(response, dict) and 'error' in response:
            self.operation_failed(response['error']['info'])
            sys.exit(errno.ENODATA)
        if success_msg:
            self.operation_ok()
        return response

    def _handle_response_with_default(self, response, default=None):
        """Handle API response returning default on not_found error."""
        if isinstance(response, dict) and 'error' in response:
            if response['error']['code'] == requests.codes.not_found:
                self.operation_ok()
                return default
            self.operation_failed(response['error']['info'])
            sys.exit(errno.ENODATA)
        self.operation_ok()
        return response

    def run(self, args=None, init_command=True, show_config=True):
        if getattr(args, 'json', False) is True:
            self._json = True
            self._quiet = True
            settings.JSON_OUTPUT = True
        else:
            self._json = False
            settings.JSON_OUTPUT = False

        if getattr(args, 'debug', False) is True:
            self._debug = True
            set_debug_log_level()

        if getattr(args, 'quiet', False) is True:
            self._quiet = True

        if init_command:
            self._init_command()

        if show_config and not self._quiet:
            self._show_config_options()
