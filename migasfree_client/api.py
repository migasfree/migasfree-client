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
import logging
from urllib.parse import urljoin

import requests

from .url_request import UrlRequest

logger = logging.getLogger('migasfree_client')


class MigasApiError(Exception):
    """Base exception for MigasApiClient errors."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.message = message
        self.code = code

    def __str__(self):
        if self.code is not None:
            return f'{self.message} (code: {self.code})'
        return str(self.message)


class MigasApiConnectionError(MigasApiError):
    """Raised when communication with the Migasfree server fails."""


class MigasApiNotFoundError(MigasApiError):
    """Raised when a requested resource is not found (HTTP 404)."""


class MigasApiUnauthorizedError(MigasApiError):
    """Raised on authentication or authorization failure (HTTP 401 / 403)."""


class MigasApiSecurityError(MigasApiError):
    """Raised when cryptographic verification (JWS/JWE/mTLS) fails."""


class MigasApiClient:
    """Decoupled REST API Client for Migasfree Server."""

    URLS = {  # noqa: RUF012
        # Command & Handshake API
        'get_server_info': '/api/v1/public/server/info/',
        'get_project_keys': '/api/v1/public/keys/project/',
        'get_repositories_keys': '/api/v1/public/keys/repositories/',
        'get_computer_id': '/api/v1/safe/computers/id/',
        'get_assigned_attributes': '/api/v1/safe/computers/attributes/assigned/',
        'get_cid_attribute': '/api/v1/safe/computers/attributes/cid/',
        'upload_computer': '/api/v1/safe/computers/',
        'upload_eot': '/api/v1/safe/eot/',
        # Sync & Inventory API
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
        # Label & Info API
        'get_label': '/api/v1/safe/computers/label/',
        'get_info': '/api/v1/safe/computers/info/',
        # Tags API
        'get_assigned_tags': '/api/v1/safe/computers/tags/assigned/',
        'get_available_tags': '/api/v1/safe/computers/tags/available/',
        'upload_tags': '/api/v1/safe/computers/tags/',
        # Packager & Repository API
        'get_packager_keys': '/api/v1/public/keys/packager/',
        'upload_package': '/api/v1/safe/packages/',
        'upload_set': '/api/v1/safe/packages/set/',
        'create_repository': '/api/v1/safe/packages/repos/',
        # Catalog API
        'get_categories': '/api/v1/safe/catalog/categories/',
        'get_available_apps': '/api/v1/safe/catalog/apps/available/',
        # Logical & Physical Devices API
        'get_available_devices': '/api/v1/safe/devices/devices/available/',
        'get_logical_devices': '/api/v1/safe/devices/logical/available/',
        'get_capabilities': '/api/v1/safe/devices/capabilities/',
        'assign_logical': '/api/v1/safe/devices/logical/assign/',
        'set_default_logical': '/api/v1/safe/devices/logical/set-default/',
    }

    def __init__(
        self,
        base_url='',
        project='',
        url_request=None,
        keys=None,
        debug=False,
        proxy='',
        cert=False,
        mtls_cert=None,
        mtls_key=None,
        ca_cert=None,
        timeout=60,
        verify_hostname=True,
    ):
        self.base_url = base_url.rstrip('/') if base_url else ''
        self.project = project
        self.debug = debug
        self.keys = keys or {}

        if url_request is not None:
            self.transport = url_request
        else:
            self.transport = UrlRequest(
                debug=debug,
                proxy=proxy,
                project=project,
                keys=self.keys,
                cert=cert,
                mtls_cert=mtls_cert,
                mtls_key=mtls_key,
                ca_cert=ca_cert,
                timeout=timeout,
                verify_hostname=verify_hostname,
            )

    def endpoint(self, path_or_key):
        """Resolve a full endpoint URL from a URL key or a relative path."""
        path = self.URLS.get(path_or_key, path_or_key)
        if not self.base_url:
            return path
        return urljoin(self.base_url + '/', path.lstrip('/'))

    def call(
        self,
        url_key,
        data=None,
        safe=True,
        keys=None,
        upload_files=None,
        exit_on_error=False,
        raise_for_status=False,
        debug=None,
        method='POST',
    ):
        """Low-level execution of an API endpoint via the underlying transport.

        Args:
            url_key: Endpoint key in self.URLS or relative URL path.
            data: Payload dictionary to send.
            safe: Whether to encrypt/sign payload via JWE/JWS.
            keys: Optional dictionary of public/private key file paths.
            upload_files: Optional files dictionary for multipart upload.
            exit_on_error: Legacy parameter passed to UrlRequest.
            raise_for_status: If True, convert error dictionaries to MigasApiError exceptions.
            debug: Optional debug flag override.
            method: HTTP method ('POST', 'GET', etc.).

        Returns:
            Decoded response from UrlRequest.
        """
        request_keys = keys or self.keys or None
        target_url = self.endpoint(url_key)
        is_debug = self.debug if debug is None else debug

        response = self.transport.run(
            url=target_url,
            data=data or {},
            debug=is_debug,
            exit_on_error=exit_on_error,
            safe=safe,
            keys=request_keys,
            upload_files=upload_files,
            method=method,
        )

        if raise_for_status and isinstance(response, dict) and 'error' in response:
            self._raise_error(response['error'])

        return response

    @staticmethod
    def _raise_error(error_data):
        """Map error dictionary to domain exceptions."""
        if isinstance(error_data, dict):
            info = error_data.get('info', 'Unknown API error')
            code = error_data.get('code')
        else:
            info = str(error_data)
            code = None

        if code == requests.codes.not_found:
            raise MigasApiNotFoundError(info, code=code)
        if code in (requests.codes.unauthorized, requests.codes.forbidden):
            raise MigasApiUnauthorizedError(info, code=code)
        if code in (errno.ECONNREFUSED, errno.ETIMEDOUT):
            raise MigasApiConnectionError(info, code=code)
        if code == errno.EBADMSG:
            raise MigasApiSecurityError(info, code=code)

        raise MigasApiError(info, code=code)

    # ----------------------------------------------------------------------
    # Core & Authentication API
    # ----------------------------------------------------------------------

    def get_server_info(self, exit_on_error=False):
        """Fetch server information."""
        return self.call('get_server_info', safe=False, exit_on_error=exit_on_error)

    def get_project_keys(self, username, password, project, platform, pms, architecture, exit_on_error=False):
        """Request project signing keys from server."""
        data = {
            'username': username,
            'password': password,
            'project': project,
            'platform': platform,
            'pms': pms,
            'architecture': architecture,
        }
        return self.call('get_project_keys', data=data, safe=False, exit_on_error=exit_on_error)

    def get_repositories_keys(self, exit_on_error=False):
        """Fetch GPG repositories keys from server."""
        return self.call('get_repositories_keys', safe=False, exit_on_error=exit_on_error, method='GET')

    def get_computer_id(self, uuid, computer_name, exit_on_error=False):
        """Retrieve computer ID assigned by the server."""
        data = {'uuid': uuid, 'name': computer_name}
        return self.call('get_computer_id', data=data, exit_on_error=exit_on_error)

    def save_computer(self, uuid, computer_name, ip_address, username, password, exit_on_error=False):
        """Register or update computer information on the server."""
        data = {
            'uuid': uuid,
            'name': computer_name,
            'ip_address': ip_address,
            'username': username,
            'password': password,
        }
        return self.call('upload_computer', data=data, exit_on_error=exit_on_error)

    def end_of_transmission(self, computer_id, exit_on_error=False):
        """Notify server that communication session has ended."""
        data = {'id': computer_id}
        return self.call('upload_eot', data=data, exit_on_error=exit_on_error)

    # ----------------------------------------------------------------------
    # Synchronization & Inventory API
    # ----------------------------------------------------------------------

    def get_properties(self, computer_id, exit_on_error=True):
        """Fetch dynamic property definitions for evaluation."""
        return self.call('get_properties', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_fault_definitions(self, computer_id, exit_on_error=True):
        """Fetch fault detection scripts/definitions."""
        return self.call('get_fault_definitions', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_repositories(self, computer_id, exit_on_error=True):
        """Fetch repository configuration list."""
        return self.call('get_repositories', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_mandatory_packages(self, computer_id, exit_on_error=True):
        """Fetch mandatory packages (install/remove sets)."""
        return self.call('get_mandatory_packages', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_devices(self, computer_id, exit_on_error=True):
        """Fetch assigned device configuration."""
        return self.call('get_devices', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_hardware_required(self, computer_id, exit_on_error=True):
        """Fetch list of required hardware attributes."""
        return self.call('get_hardware_required', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_traits(self, computer_id, exit_on_error=True):
        """Fetch computer traits."""
        return self.call('get_traits', data={'id': computer_id}, exit_on_error=exit_on_error)

    def upload_attributes(self, attributes, exit_on_error=True):
        """Upload evaluated attributes dictionary to server."""
        return self.call('upload_attributes', data=attributes, exit_on_error=exit_on_error)

    def upload_faults(self, faults_data, exit_on_error=True):
        """Upload detected faults data to server."""
        return self.call('upload_faults', data=faults_data, exit_on_error=exit_on_error)

    def upload_hardware(self, hardware_data, exit_on_error=True):
        """Upload hardware inventory data to server."""
        return self.call('upload_hardware', data=hardware_data, exit_on_error=exit_on_error)

    def upload_software(self, software_data, exit_on_error=True):
        """Upload software packages inventory and changes."""
        return self.call('upload_software', data=software_data, exit_on_error=exit_on_error)

    def upload_devices_changes(self, devices_data, exit_on_error=True):
        """Upload detected changes in hardware devices (e.g. printers)."""
        return self.call('upload_devices_changes', data=devices_data, exit_on_error=exit_on_error)

    def upload_sync(self, sync_data, exit_on_error=True):
        """Upload final synchronization summary."""
        return self.call('upload_sync', data=sync_data, exit_on_error=exit_on_error)

    def upload_errors(self, computer_id, description, exit_on_error=False):
        """Upload error log description to server."""
        data = {'id': computer_id, 'description': description}
        return self.call('upload_errors', data=data, exit_on_error=exit_on_error)

    # ----------------------------------------------------------------------
    # Catalog & Packaging API
    # ----------------------------------------------------------------------

    def get_categories(self, exit_on_error=True):
        """Fetch catalog categories."""
        return self.call('get_categories', exit_on_error=exit_on_error)

    def get_available_apps(self, data=None, exit_on_error=True):
        """Fetch available catalog applications."""
        return self.call('get_available_apps', data=data or {}, exit_on_error=exit_on_error)

    def get_packager_keys(self, username, password, project, exit_on_error=True):
        """Fetch packager signing keys."""
        data = {'username': username, 'password': password, 'project': project}
        return self.call('get_packager_keys', data=data, safe=False, exit_on_error=exit_on_error)

    def upload_package(self, data, upload_files, keys=None, exit_on_error=True):
        """Upload a package file to the server store."""
        return self.call('upload_package', data=data, upload_files=upload_files, keys=keys, exit_on_error=exit_on_error)

    def upload_set(self, data, upload_files, keys=None, exit_on_error=True):
        """Upload package set definitions and metadata."""
        return self.call('upload_set', data=data, upload_files=upload_files, keys=keys, exit_on_error=exit_on_error)

    def create_repository(self, data, keys=None, exit_on_error=True):
        """Trigger repository generation on server."""
        return self.call('create_repository', data=data, keys=keys, exit_on_error=exit_on_error)

    # ----------------------------------------------------------------------
    # Devices, Tags, Labels & Information API
    # ----------------------------------------------------------------------

    def get_available_devices(self, data=None, exit_on_error=True):
        """Fetch available hardware devices for assignment."""
        return self.call('get_available_devices', data=data or {}, exit_on_error=exit_on_error)

    def get_logical_devices(self, data=None, exit_on_error=True):
        """Fetch logical device mapping."""
        return self.call('get_logical_devices', data=data or {}, exit_on_error=exit_on_error)

    def get_capabilities(self, data=None, exit_on_error=True):
        """Fetch device capabilities."""
        return self.call('get_capabilities', data=data or {}, exit_on_error=exit_on_error)

    def assign_logical_device(self, data, exit_on_error=True):
        """Assign logical device to computer."""
        return self.call('assign_logical', data=data, exit_on_error=exit_on_error)

    def set_default_logical_device(self, data, exit_on_error=True):
        """Set default logical device."""
        return self.call('set_default_logical', data=data, exit_on_error=exit_on_error)

    def get_assigned_tags(self, computer_id, exit_on_error=True):
        """Fetch tags assigned to this computer."""
        return self.call('get_assigned_tags', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_available_tags(self, computer_id, exit_on_error=False):
        """Fetch all available tags on server."""
        return self.call('get_available_tags', data={'id': computer_id}, exit_on_error=exit_on_error)

    def upload_tags(self, computer_id, tags, exit_on_error=True):
        """Upload tags assignment for this computer."""
        data = {'id': computer_id, 'tags': tags}
        return self.call('upload_tags', data=data, exit_on_error=exit_on_error)

    def get_label(self, computer_id, exit_on_error=True):
        """Fetch label configuration for this computer."""
        return self.call('get_label', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_info(self, computer_id, exit_on_error=True):
        """Fetch full computer details and status."""
        return self.call('get_info', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_assigned_attributes(self, computer_id, exit_on_error=False):
        """Fetch attributes already assigned on server."""
        return self.call('get_assigned_attributes', data={'id': computer_id}, exit_on_error=exit_on_error)

    def get_cid_attribute(self, computer_id, exit_on_error=False):
        """Fetch CID attribute."""
        return self.call('get_cid_attribute', data={'id': computer_id}, exit_on_error=exit_on_error)
