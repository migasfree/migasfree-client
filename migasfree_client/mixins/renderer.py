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

"""
Renderer mixin (delegates to ConsoleRenderer).
Maintained for backwards compatibility.
"""

import gettext
import logging

from ..services.renderer import ConsoleRenderer

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')


def show_stage(obj, msg, stage):
    """Show a progress stage message on obj."""
    try:
        obj._show_message(msg, stage=stage)
    except (TypeError, AttributeError):
        if hasattr(obj, '_show_message'):
            obj._show_message(msg)


class RendererMixin:
    """
    Mixin for console output and formatting.
    Delegates operations to ConsoleRenderer.
    """

    @property
    def renderer(self):
        if not hasattr(self, '_renderer') or self._renderer is None:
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

    def show_stage(self, msg, stage):
        show_stage(self, msg, stage)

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
