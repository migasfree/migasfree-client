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
Unit tests for migasfree_client.api module (MigasApiClient).
"""

import errno
import unittest
from unittest.mock import MagicMock, patch

import requests

from migasfree_client.api import (
    MigasApiClient,
    MigasApiConnectionError,
    MigasApiError,
    MigasApiNotFoundError,
    MigasApiSecurityError,
    MigasApiUnauthorizedError,
)


class TestMigasApiExceptions(unittest.TestCase):
    """Tests for custom API exceptions."""

    def test_api_error_str_without_code(self):
        err = MigasApiError('Something went wrong')
        self.assertEqual(str(err), 'Something went wrong')
        self.assertIsNone(err.code)

    def test_api_error_str_with_code(self):
        err = MigasApiError('Not found', code=404)
        self.assertEqual(str(err), 'Not found (code: 404)')
        self.assertEqual(err.code, 404)

    def test_subclass_inheritance(self):
        self.assertTrue(issubclass(MigasApiConnectionError, MigasApiError))
        self.assertTrue(issubclass(MigasApiNotFoundError, MigasApiError))
        self.assertTrue(issubclass(MigasApiUnauthorizedError, MigasApiError))
        self.assertTrue(issubclass(MigasApiSecurityError, MigasApiError))


class TestMigasApiClientInit(unittest.TestCase):
    """Tests for MigasApiClient initialization."""

    def test_init_defaults(self):
        with patch('migasfree_client.api.UrlRequest') as mock_url_request_cls:
            client = MigasApiClient()
            self.assertEqual(client.base_url, '')
            self.assertEqual(client.project, '')
            self.assertFalse(client.debug)
            self.assertEqual(client.keys, {})
            mock_url_request_cls.assert_called_once_with(
                debug=False,
                proxy='',
                project='',
                keys={},
                cert=False,
                mtls_cert=None,
                mtls_key=None,
                ca_cert=None,
                timeout=60,
                verify_hostname=True,
            )

    def test_init_custom_url_request(self):
        mock_transport = MagicMock()
        client = MigasApiClient(
            base_url='http://migasfree.org/',
            project='test-project',
            url_request=mock_transport,
            debug=True,
            keys={'private': 'priv.pem'},
        )
        self.assertEqual(client.base_url, 'http://migasfree.org')
        self.assertEqual(client.project, 'test-project')
        self.assertTrue(client.debug)
        self.assertEqual(client.keys, {'private': 'priv.pem'})
        self.assertIs(client.transport, mock_transport)


class TestMigasApiClientEndpoint(unittest.TestCase):
    """Tests for endpoint resolution."""

    def test_endpoint_with_base_url(self):
        client = MigasApiClient(base_url='https://migas.example.com', url_request=MagicMock())
        self.assertEqual(
            client.endpoint('get_server_info'),
            'https://migas.example.com/api/v1/public/server/info/',
        )
        self.assertEqual(
            client.endpoint('/custom/endpoint/'),
            'https://migas.example.com/custom/endpoint/',
        )

    def test_endpoint_without_base_url(self):
        client = MigasApiClient(base_url='', url_request=MagicMock())
        self.assertEqual(
            client.endpoint('get_server_info'),
            '/api/v1/public/server/info/',
        )
        self.assertEqual(
            client.endpoint('/custom/endpoint/'),
            '/custom/endpoint/',
        )


class TestMigasApiClientCall(unittest.TestCase):
    """Tests for low-level call() and error handling."""

    def setUp(self):
        self.transport = MagicMock()
        self.client = MigasApiClient(
            base_url='https://migas.example.com',
            url_request=self.transport,
            keys={'public': 'pub.pem'},
            debug=False,
        )

    def test_call_successful(self):
        self.transport.run.return_value = {'id': 42, 'name': 'pc-1'}

        response = self.client.call('get_computer_id', data={'uuid': '123'}, safe=True)

        self.assertEqual(response, {'id': 42, 'name': 'pc-1'})
        self.transport.run.assert_called_once_with(
            url='https://migas.example.com/api/v1/safe/computers/id/',
            data={'uuid': '123'},
            debug=False,
            exit_on_error=False,
            safe=True,
            keys={'public': 'pub.pem'},
            upload_files=None,
            method='POST',
        )

    def test_call_custom_keys(self):
        self.transport.run.return_value = {}
        override_keys = {'private': 'override.pem'}

        self.client.call('get_server_info', keys=override_keys, safe=False)

        self.transport.run.assert_called_once_with(
            url='https://migas.example.com/api/v1/public/server/info/',
            data={},
            debug=False,
            exit_on_error=False,
            safe=False,
            keys=override_keys,
            upload_files=None,
            method='POST',
        )

    def test_call_error_without_raise_for_status(self):
        error_resp = {'error': {'info': 'Not found', 'code': 404}}
        self.transport.run.return_value = error_resp

        result = self.client.call('get_info', raise_for_status=False)
        self.assertEqual(result, error_resp)

    def test_call_raise_for_status_not_found(self):
        self.transport.run.return_value = {'error': {'info': 'Computer not found', 'code': requests.codes.not_found}}

        with self.assertRaises(MigasApiNotFoundError) as ctx:
            self.client.call('get_info', raise_for_status=True)

        self.assertIn('Computer not found', str(ctx.exception))
        self.assertEqual(ctx.exception.code, 404)

    def test_call_raise_for_status_unauthorized(self):
        self.transport.run.return_value = {'error': {'info': 'Forbidden', 'code': requests.codes.forbidden}}

        with self.assertRaises(MigasApiUnauthorizedError) as ctx:
            self.client.call('get_info', raise_for_status=True)

        self.assertEqual(ctx.exception.code, 403)

    def test_call_raise_for_status_connection_error(self):
        self.transport.run.return_value = {'error': {'info': 'Connection refused', 'code': errno.ECONNREFUSED}}

        with self.assertRaises(MigasApiConnectionError) as ctx:
            self.client.call('get_info', raise_for_status=True)

        self.assertEqual(ctx.exception.code, errno.ECONNREFUSED)

    def test_call_raise_for_status_security_error(self):
        self.transport.run.return_value = {'error': {'info': 'Invalid Signature', 'code': errno.EBADMSG}}

        with self.assertRaises(MigasApiSecurityError) as ctx:
            self.client.call('get_info', raise_for_status=True)

        self.assertEqual(ctx.exception.code, errno.EBADMSG)
        self.assertIn('Invalid Signature', str(ctx.exception))

    def test_call_raise_for_status_generic_error(self):
        self.transport.run.return_value = {'error': {'info': 'Server error', 'code': 500}}

        with self.assertRaises(MigasApiError) as ctx:
            self.client.call('get_info', raise_for_status=True)

        self.assertEqual(ctx.exception.code, 500)

    def test_call_raise_for_status_string_error(self):
        self.transport.run.return_value = {'error': 'Raw error string'}

        with self.assertRaises(MigasApiError) as ctx:
            self.client.call('get_info', raise_for_status=True)

        self.assertIn('Raw error string', str(ctx.exception))


class TestMigasApiClientMethods(unittest.TestCase):
    """Tests for semantic high-level API methods."""

    def setUp(self):
        self.client = MigasApiClient(base_url='https://migas.example.com', url_request=MagicMock())
        self.client.call = MagicMock()

    # Core & Auth
    def test_get_server_info(self):
        self.client.get_server_info(exit_on_error=False)
        self.client.call.assert_called_once_with('get_server_info', safe=False, exit_on_error=False)

    def test_get_project_keys(self):
        self.client.get_project_keys(
            username='user',
            password='pwd',
            project='proj',
            platform='linux',
            pms='apt',
            architecture='x86_64',
            exit_on_error=True,
        )
        self.client.call.assert_called_once_with(
            'get_project_keys',
            data={
                'username': 'user',
                'password': 'pwd',
                'project': 'proj',
                'platform': 'linux',
                'pms': 'apt',
                'architecture': 'x86_64',
            },
            safe=False,
            exit_on_error=True,
        )

    def test_get_repositories_keys(self):
        self.client.get_repositories_keys(exit_on_error=False)
        self.client.call.assert_called_once_with('get_repositories_keys', safe=False, exit_on_error=False, method='GET')

    def test_get_computer_id(self):
        self.client.get_computer_id('uuid-123', 'host-01', exit_on_error=False)
        self.client.call.assert_called_once_with(
            'get_computer_id',
            data={'uuid': 'uuid-123', 'name': 'host-01'},
            exit_on_error=False,
        )

    def test_save_computer(self):
        self.client.save_computer('uuid-123', 'host-01', '192.168.1.10', 'admin', 'secret', exit_on_error=False)
        self.client.call.assert_called_once_with(
            'upload_computer',
            data={
                'uuid': 'uuid-123',
                'name': 'host-01',
                'ip_address': '192.168.1.10',
                'username': 'admin',
                'password': 'secret',
            },
            exit_on_error=False,
        )

    def test_end_of_transmission(self):
        self.client.end_of_transmission(42, exit_on_error=False)
        self.client.call.assert_called_once_with('upload_eot', data={'id': 42}, exit_on_error=False)

    # Sync & Inventory
    def test_get_properties(self):
        self.client.get_properties(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_properties', data={'id': 42}, exit_on_error=True)

    def test_get_fault_definitions(self):
        self.client.get_fault_definitions(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_fault_definitions', data={'id': 42}, exit_on_error=True)

    def test_get_repositories(self):
        self.client.get_repositories(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_repositories', data={'id': 42}, exit_on_error=True)

    def test_get_mandatory_packages(self):
        self.client.get_mandatory_packages(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_mandatory_packages', data={'id': 42}, exit_on_error=True)

    def test_get_devices(self):
        self.client.get_devices(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_devices', data={'id': 42}, exit_on_error=True)

    def test_get_hardware_required(self):
        self.client.get_hardware_required(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_hardware_required', data={'id': 42}, exit_on_error=True)

    def test_get_traits(self):
        self.client.get_traits(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_traits', data={'id': 42}, exit_on_error=True)

    def test_upload_attributes(self):
        attrs = {'os': 'linux', 'memory': '16GB'}
        self.client.upload_attributes(attrs, exit_on_error=True)
        self.client.call.assert_called_once_with('upload_attributes', data=attrs, exit_on_error=True)

    def test_upload_faults(self):
        faults = {'id': 42, 'faults': []}
        self.client.upload_faults(faults, exit_on_error=True)
        self.client.call.assert_called_once_with('upload_faults', data=faults, exit_on_error=True)

    def test_upload_hardware(self):
        hw = {'id': 42, 'cpu': 'Intel'}
        self.client.upload_hardware(hw, exit_on_error=True)
        self.client.call.assert_called_once_with('upload_hardware', data=hw, exit_on_error=True)

    def test_upload_software(self):
        sw = {'id': 42, 'packages': []}
        self.client.upload_software(sw, exit_on_error=True)
        self.client.call.assert_called_once_with('upload_software', data=sw, exit_on_error=True)

    def test_upload_devices_changes(self):
        devs = {'id': 42, 'devices': []}
        self.client.upload_devices_changes(devs, exit_on_error=True)
        self.client.call.assert_called_once_with('upload_devices_changes', data=devs, exit_on_error=True)

    def test_upload_sync(self):
        sync_data = {'id': 42, 'status': 'success'}
        self.client.upload_sync(sync_data, exit_on_error=True)
        self.client.call.assert_called_once_with('upload_sync', data=sync_data, exit_on_error=True)

    def test_upload_errors(self):
        self.client.upload_errors(42, 'traceback message', exit_on_error=False)
        self.client.call.assert_called_once_with(
            'upload_errors',
            data={'id': 42, 'description': 'traceback message'},
            exit_on_error=False,
        )

    # Catalog & Packaging
    def test_get_categories(self):
        self.client.get_categories(exit_on_error=True)
        self.client.call.assert_called_once_with('get_categories', exit_on_error=True)

    def test_get_available_apps(self):
        self.client.get_available_apps(data={'category': 1}, exit_on_error=True)
        self.client.call.assert_called_once_with('get_available_apps', data={'category': 1}, exit_on_error=True)

    def test_get_packager_keys(self):
        self.client.get_packager_keys('packager_user', 'pass', 'proj', exit_on_error=True)
        self.client.call.assert_called_once_with(
            'get_packager_keys',
            data={'username': 'packager_user', 'password': 'pass', 'project': 'proj'},
            safe=False,
            exit_on_error=True,
        )

    def test_upload_package(self):
        data = {'name': 'pkg'}
        files = {'file': b'content'}
        self.client.upload_package(data, upload_files=files, exit_on_error=True)
        self.client.call.assert_called_once_with(
            'upload_package',
            data=data,
            upload_files=files,
            keys=None,
            exit_on_error=True,
        )

    def test_upload_set(self):
        data = {'name': 'set'}
        files = {'file': b'content'}
        self.client.upload_set(data, upload_files=files, exit_on_error=True)
        self.client.call.assert_called_once_with(
            'upload_set',
            data=data,
            upload_files=files,
            keys=None,
            exit_on_error=True,
        )

    def test_create_repository(self):
        data = {'project': 'proj'}
        self.client.create_repository(data, exit_on_error=True)
        self.client.call.assert_called_once_with('create_repository', data=data, keys=None, exit_on_error=True)

    # Devices, Tags, Labels & Information
    def test_get_available_devices(self):
        self.client.get_available_devices(data={'filter': 'usb'}, exit_on_error=True)
        self.client.call.assert_called_once_with('get_available_devices', data={'filter': 'usb'}, exit_on_error=True)

    def test_get_logical_devices(self):
        self.client.get_logical_devices(data={'filter': 'printers'}, exit_on_error=True)
        self.client.call.assert_called_once_with('get_logical_devices', data={'filter': 'printers'}, exit_on_error=True)

    def test_get_capabilities(self):
        self.client.get_capabilities(data={'device_id': 5}, exit_on_error=True)
        self.client.call.assert_called_once_with('get_capabilities', data={'device_id': 5}, exit_on_error=True)

    def test_assign_logical_device(self):
        data = {'computer_id': 42, 'device_id': 5}
        self.client.assign_logical_device(data, exit_on_error=True)
        self.client.call.assert_called_once_with('assign_logical', data=data, exit_on_error=True)

    def test_set_default_logical_device(self):
        data = {'computer_id': 42, 'device_id': 5}
        self.client.set_default_logical_device(data, exit_on_error=True)
        self.client.call.assert_called_once_with('set_default_logical', data=data, exit_on_error=True)

    def test_get_assigned_tags(self):
        self.client.get_assigned_tags(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_assigned_tags', data={'id': 42}, exit_on_error=True)

    def test_get_available_tags(self):
        self.client.get_available_tags(42, exit_on_error=False)
        self.client.call.assert_called_once_with('get_available_tags', data={'id': 42}, exit_on_error=False)

    def test_upload_tags(self):
        tags = ['tag1', 'tag2']
        self.client.upload_tags(42, tags, exit_on_error=True)
        self.client.call.assert_called_once_with('upload_tags', data={'id': 42, 'tags': tags}, exit_on_error=True)

    def test_get_label(self):
        self.client.get_label(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_label', data={'id': 42}, exit_on_error=True)

    def test_get_info(self):
        self.client.get_info(42, exit_on_error=True)
        self.client.call.assert_called_once_with('get_info', data={'id': 42}, exit_on_error=True)

    def test_get_assigned_attributes(self):
        self.client.get_assigned_attributes(42, exit_on_error=False)
        self.client.call.assert_called_once_with('get_assigned_attributes', data={'id': 42}, exit_on_error=False)

    def test_get_cid_attribute(self):
        self.client.get_cid_attribute(42, exit_on_error=False)
        self.client.call.assert_called_once_with('get_cid_attribute', data={'id': 42}, exit_on_error=False)
