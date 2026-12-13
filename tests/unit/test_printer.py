"""
Unit tests for migasfree_client.devices.printer module

These tests ensure the Printer.load_device method works correctly
before refactoring to reduce cyclomatic complexity.
"""

from unittest.mock import MagicMock, patch

import pytest

from migasfree_client.devices import cupswrapper as cups_module
from migasfree_client.devices.cupswrapper import Cupswrapper
from migasfree_client.devices.printer import Printer


class TestPrinterInit:
    """Tests for Printer initialization"""

    def test_init_without_device(self):
        """Test Printer initialization without device"""
        printer = Printer(server='test.server.com')
        assert printer.server == 'test.server.com'
        assert printer.printer_data == {}
        assert printer.conn == ''
        assert printer.port == ''
        assert printer.uri == ''

    def test_init_with_device(self):
        """Test Printer initialization with device calls load_device"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
                'NAME': 'TestPrinter',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 42,
        }
        printer = Printer(server='test.server.com', device=device)
        assert printer.server == 'test.server.com'
        assert printer.logical_id == 42


class TestLoadDeviceTCP:
    """Tests for load_device with TCP connection"""

    def test_tcp_with_all_fields(self):
        """Test TCP connection with all fields present"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office A',
                'NAME': 'PrinterA',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.conn == device['TCP']
        assert printer.port == '9100'
        assert printer.uri == 'socket://192.168.1.100:9100'
        assert printer.location == 'Office A'
        assert printer.logical_id == 1

    def test_tcp_with_custom_port(self):
        """Test TCP connection with custom port"""
        device = {
            'TCP': {
                'IP': '10.0.0.50',
                'PORT': '515',
                'LOCATION': 'Reception',
            },
            'manufacturer': 'Canon',
            'model': 'MX920',
            'capability': 'print',
            'name': 'reception_printer',
            'id': 5,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '515'
        assert printer.uri == 'socket://10.0.0.50:515'

    def test_tcp_with_default_port(self):
        """Test TCP connection defaults to port 9100 when PORT is empty"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '',
                'LOCATION': 'Office',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '9100'

    def test_tcp_with_undefined_port(self):
        """Test TCP connection defaults to port 9100 when PORT is 'undefined'"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': 'undefined',
                'LOCATION': 'Office',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '9100'

    def test_tcp_without_port_key(self):
        """Test TCP connection without PORT key defaults to 9100"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'LOCATION': 'Office',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '9100'


class TestLoadDeviceLPT:
    """Tests for load_device with LPT (parallel) connection"""

    def test_lpt_with_port(self):
        """Test LPT connection with specified port"""
        device = {
            'LPT': {
                'PORT': '1',
                'LOCATION': 'Workshop',
            },
            'manufacturer': 'Epson',
            'model': 'FX-890',
            'capability': 'print',
            'name': 'dot_matrix',
            'id': 10,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.conn == device['LPT']
        assert printer.port == '1'
        assert printer.uri == 'parallel:/dev/lp1'
        assert printer.location == 'Workshop'

    def test_lpt_with_empty_port(self):
        """Test LPT connection defaults to port 0 when empty"""
        device = {
            'LPT': {
                'PORT': '',
                'LOCATION': 'Workshop',
            },
            'manufacturer': 'Epson',
            'model': 'FX-890',
            'capability': 'print',
            'name': 'dot_matrix',
            'id': 10,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '0'
        assert printer.uri == 'parallel:/dev/lp0'

    def test_lpt_with_undefined_port(self):
        """Test LPT connection defaults to port 0 when 'undefined'"""
        device = {
            'LPT': {
                'PORT': 'undefined',
                'LOCATION': 'Workshop',
            },
            'manufacturer': 'Epson',
            'model': 'FX-890',
            'capability': 'print',
            'name': 'dot_matrix',
            'id': 10,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '0'
        assert printer.uri == 'parallel:/dev/lp0'


class TestLoadDeviceUSB:
    """Tests for load_device with USB connection"""

    def test_usb_with_port(self):
        """Test USB connection with specified port"""
        device = {
            'USB': {
                'PORT': '2',
                'LOCATION': 'Desk',
            },
            'manufacturer': 'Brother',
            'model': 'HL-2270',
            'capability': 'print',
            'name': 'usb_printer',
            'id': 20,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.conn == device['USB']
        assert printer.port == '2'
        assert printer.uri == 'parallel:/dev/usb/lp2'

    def test_usb_with_empty_port(self):
        """Test USB connection defaults to port 0"""
        device = {
            'USB': {
                'PORT': '',
                'LOCATION': 'Desk',
            },
            'manufacturer': 'Brother',
            'model': 'HL-2270',
            'capability': 'print',
            'name': 'usb_printer',
            'id': 20,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '0'
        assert printer.uri == 'parallel:/dev/usb/lp0'


class TestLoadDeviceSRL:
    """Tests for load_device with Serial connection"""

    def test_srl_with_port(self):
        """Test Serial connection with specified port"""
        device = {
            'SRL': {
                'PORT': '1',
                'LOCATION': 'Lab',
            },
            'manufacturer': 'OKI',
            'model': 'ML320',
            'capability': 'print',
            'name': 'serial_printer',
            'id': 30,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.conn == device['SRL']
        assert printer.port == '1'
        assert printer.uri == 'serial:/dev/ttyS1'

    def test_srl_with_empty_port(self):
        """Test Serial connection defaults to port 0"""
        device = {
            'SRL': {
                'PORT': '',
                'LOCATION': 'Lab',
            },
            'manufacturer': 'OKI',
            'model': 'ML320',
            'capability': 'print',
            'name': 'serial_printer',
            'id': 30,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.port == '0'
        assert printer.uri == 'serial:/dev/ttyS0'


class TestLoadDeviceLPD:
    """Tests for load_device with LPD connection"""

    def test_lpd_with_all_fields(self):
        """Test LPD connection with all required fields"""
        device = {
            'LPD': {
                'IP': '192.168.1.200',
                'PORT': 'queue1',
                'LOCATION': 'Print Room',
            },
            'manufacturer': 'Kyocera',
            'model': 'TASKalfa',
            'capability': 'print',
            'name': 'lpd_printer',
            'id': 40,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.conn == device['LPD']
        assert printer.uri == 'lpd://192.168.1.200/queue1'
        assert printer.location == 'Print Room'

    def test_lpd_missing_ip(self):
        """Test LPD connection without IP does not set URI"""
        device = {
            'LPD': {
                'PORT': 'queue1',
                'LOCATION': 'Print Room',
            },
            'manufacturer': 'Kyocera',
            'model': 'TASKalfa',
            'capability': 'print',
            'name': 'lpd_printer',
            'id': 40,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.uri == ''


class TestLoadDeviceMetadata:
    """Tests for device metadata extraction in load_device"""

    def test_info_format(self):
        """Test info is formatted correctly"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet Pro',
            'capability': 'print',
            'name': 'main_printer',
            'id': 100,
        }
        printer = Printer()
        printer.load_device(device)

        expected_info = 'HP__LaserJet Pro__print__main_printer__100'
        assert printer.info == expected_info

    def test_name_with_custom_name(self):
        """Test name uses custom NAME from connection"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
                'NAME': 'CustomPrinterName',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'device_name',
            'id': 1,
        }
        printer = Printer()
        printer.load_device(device)

        expected_name = 'CustomPrinterName__print__device_name'
        assert printer.name == expected_name

    def test_name_without_custom_name(self):
        """Test name uses manufacturer/model when NAME is missing"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
            },
            'manufacturer': 'Canon',
            'model': 'PIXMA',
            'capability': 'scan',
            'name': 'scanner1',
            'id': 2,
        }
        printer = Printer()
        printer.load_device(device)

        expected_name = 'Canon__PIXMA__scan__scanner1'
        assert printer.name == expected_name

    def test_name_with_empty_name(self):
        """Test name uses manufacturer/model when NAME is empty"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
                'NAME': '',
            },
            'manufacturer': 'Canon',
            'model': 'PIXMA',
            'capability': 'scan',
            'name': 'scanner1',
            'id': 2,
        }
        printer = Printer()
        printer.load_device(device)

        expected_name = 'Canon__PIXMA__scan__scanner1'
        assert printer.name == expected_name

    def test_name_with_undefined_name(self):
        """Test name uses manufacturer/model when NAME is 'undefined'"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
                'NAME': 'undefined',
            },
            'manufacturer': 'Canon',
            'model': 'PIXMA',
            'capability': 'scan',
            'name': 'scanner1',
            'id': 2,
        }
        printer = Printer()
        printer.load_device(device)

        expected_name = 'Canon__PIXMA__scan__scanner1'
        assert printer.name == expected_name

    def test_driver_from_device(self):
        """Test driver is extracted from device"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
            'driver': 'gutenprint',
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.driver == 'gutenprint'

    def test_driver_missing(self):
        """Test driver is None when missing from device"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.driver is None

    def test_load_device_returns_self(self):
        """Test load_device returns self for chaining"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
                'LOCATION': 'Office',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
        }
        printer = Printer()
        result = printer.load_device(device)

        assert result is printer

    def test_location_empty_when_not_present(self):
        """Test location is empty when LOCATION not in conn"""
        device = {
            'TCP': {
                'IP': '192.168.1.100',
                'PORT': '9100',
            },
            'manufacturer': 'HP',
            'model': 'LaserJet',
            'capability': 'print',
            'name': 'printer1',
            'id': 1,
        }
        printer = Printer()
        printer.load_device(device)

        assert printer.location == ''


class TestPrinterIsChanged:
    """Tests for Printer.is_changed method"""

    def test_is_changed_when_printer_data_empty(self):
        """Test is_changed returns True when printer_data is empty"""
        printer = Printer()
        printer.printer_data = {}
        assert printer.is_changed() is True

    def test_is_changed_when_all_match(self):
        """Test is_changed returns False when all printer_data matches"""
        printer = Printer()
        printer.info = 'HP__LaserJet__print__printer1__1'
        printer.location = 'Office'
        printer.uri = 'socket://192.168.1.100:9100'
        printer.printer_data = {
            'printer-info': 'HP__LaserJet__print__printer1__1',
            'printer-location': 'Office',
            'device-uri': 'socket://192.168.1.100:9100',
        }
        assert printer.is_changed() is False

    def test_is_changed_when_info_differs(self):
        """Test is_changed returns True when printer-info differs"""
        printer = Printer()
        printer.info = 'HP__LaserJet__print__printer1__1'
        printer.location = 'Office'
        printer.uri = 'socket://192.168.1.100:9100'
        printer.printer_data = {
            'printer-info': 'Canon__PIXMA__print__printer1__1',
            'printer-location': 'Office',
            'device-uri': 'socket://192.168.1.100:9100',
        }
        assert printer.is_changed() is True

    def test_is_changed_when_location_differs(self):
        """Test is_changed returns True when printer-location differs"""
        printer = Printer()
        printer.info = 'HP__LaserJet__print__printer1__1'
        printer.location = 'Office A'
        printer.uri = 'socket://192.168.1.100:9100'
        printer.printer_data = {
            'printer-info': 'HP__LaserJet__print__printer1__1',
            'printer-location': 'Office B',
            'device-uri': 'socket://192.168.1.100:9100',
        }
        assert printer.is_changed() is True

    def test_is_changed_when_uri_differs(self):
        """Test is_changed returns True when device-uri differs"""
        printer = Printer()
        printer.info = 'HP__LaserJet__print__printer1__1'
        printer.location = 'Office'
        printer.uri = 'socket://192.168.1.100:9100'
        printer.printer_data = {
            'printer-info': 'HP__LaserJet__print__printer1__1',
            'printer-location': 'Office',
            'device-uri': 'socket://192.168.1.101:9100',
        }
        assert printer.is_changed() is True


class TestPrinterFactory:
    """Tests for Printer factory pattern"""

    def test_register_and_factory(self):
        """Test registering and retrieving a printer subclass"""

        @Printer.register('test_printer')
        class TestPrinter(Printer):
            pass

        result = Printer.factory('test_printer')
        assert result is TestPrinter

    def test_factory_unknown_entity_raises(self):
        """Test factory raises KeyError for unknown entity"""
        with pytest.raises(KeyError):
            Printer.factory('unknown_printer')


class TestPrinterStateReset:
    """Tests ensuring load_device resets mutable state on reused instances"""

    def test_load_device_resets_previous_device_fields(self):
        printer = Printer(server='migas.example.org')
        first_device = {
            'TCP': {
                'IP': '192.168.1.10',
                'PORT': '9100',
                'LOCATION': 'Floor 1',
                'NAME': 'FirstName',
            },
            'manufacturer': 'HP',
            'model': 'M404',
            'capability': 'print',
            'name': 'p1',
            'id': 11,
            'driver': '/usr/share/ppd/hp.ppd',
        }
        printer.load_device(first_device)
        printer.printer_name = 'FirstName__print__p1'
        printer.printer_data = {'printer-info': printer.info}

        second_device = {
            'LPD': {
                'PORT': 'raw',
            },
            'manufacturer': 'Brother',
            'model': 'HL5450',
            'capability': 'print',
            'name': 'p2',
            'id': 22,
        }
        printer.load_device(second_device)

        assert printer.location == ''
        assert printer.uri == ''
        assert printer.port == ''
        assert printer.driver is None
        assert printer.printer_name == ''
        assert printer.printer_data == {}
        assert printer.name == 'Brother__HL5450__print__p2'
        assert printer.logical_id == 22

    def test_is_changed_handles_partial_printer_data_without_key_error(self):
        printer = Printer()
        printer.info = 'HP__LaserJet__print__p1__1'
        printer.location = 'Office'
        printer.uri = 'socket://192.168.1.10:9100'
        printer.printer_data = {'printer-info': 'HP__LaserJet__print__p1__1'}

        assert printer.is_changed() is True


class _FakeIPPError(Exception):
    pass


class TestCupswrapper:
    """Unit tests for Cupswrapper URI handling, driver MD5 tracking, and CUPS calls"""

    def _sample_device(self, cupswrapper_prefix=None, driver='/tmp/sample.ppd', dev_id=7):
        tcp = {
            'IP': '10.10.0.25',
            'PORT': '9100',
            'LOCATION': 'Lab',
        }
        if cupswrapper_prefix is not None:
            tcp['CUPSWRAPPER'] = cupswrapper_prefix
        return {
            'TCP': tcp,
            'manufacturer': 'Ricoh',
            'model': 'MP301',
            'capability': 'print',
            'name': f'ricoh_{dev_id}',
            'id': dev_id,
            'driver': driver,
        }

    def test_load_device_applies_cupswrapper_prefix_on_reused_instance(self):
        wrapper = Cupswrapper(server='migas.example.org')

        wrapper.load_device(self._sample_device(cupswrapper_prefix='tea4cups'))
        assert wrapper.uri == 'tea4cups:socket://10.10.0.25:9100'

        # Loading a subsequent printer without CUPSWRAPPER must not leak the prefix
        wrapper.load_device(self._sample_device(cupswrapper_prefix=None, dev_id=8))
        assert wrapper.uri == 'socket://10.10.0.25:9100'

    def test_init_with_device_applies_cupswrapper_prefix_once(self):
        wrapper = Cupswrapper(
            server='migas.example.org',
            device=self._sample_device(cupswrapper_prefix='beh'),
        )
        assert wrapper.uri == 'beh:socket://10.10.0.25:9100'

    def test_install_with_ppd_writes_md5_and_tracks_changes(self, tmp_path):
        ppd_file = tmp_path / 'driver.ppd'
        ppd_file.write_text('*PPD-Adobe: "4.3"\n', encoding='utf-8')

        fake_cups = MagicMock()
        fake_cups.IPPError = _FakeIPPError
        fake_conn = MagicMock()
        fake_cups.Connection.return_value = fake_conn

        with patch.object(cups_module, 'DEVICES_PATH', str(tmp_path)), patch.object(
            cups_module, 'cups', fake_cups, create=True
        ):
            wrapper = Cupswrapper(
                server='migas.example.org:8443',
                device=self._sample_device(driver=str(ppd_file), dev_id=15),
            )
            assert wrapper.is_driver_changed() is True
            assert wrapper.install() is True

            fake_conn.addPrinter.assert_called_once_with(
                name=wrapper.name,
                filename=str(ppd_file),
                info=wrapper.info,
                location=wrapper.location,
                device=wrapper.uri,
            )
            fake_conn.acceptJobs.assert_called_once_with(wrapper.name)
            fake_conn.enablePrinter.assert_called_once_with(wrapper.name)

            assert wrapper.is_driver_changed() is False

            # Modifying PPD content triggers driver change detection
            ppd_file.write_text('*PPD-Adobe: "4.3"\n*ModelName: "Updated"\n', encoding='utf-8')
            assert wrapper.is_driver_changed() is True

            # Removing PPD file must return True cleanly instead of raising FileNotFoundError
            ppd_file.unlink()
            assert wrapper.is_driver_changed() is True
            assert wrapper.install() is False

    def test_install_driverless_printer_succeeds_without_ppd(self, tmp_path):
        fake_cups = MagicMock()
        fake_cups.IPPError = _FakeIPPError
        fake_conn = MagicMock()
        fake_cups.Connection.return_value = fake_conn

        with patch.object(cups_module, 'DEVICES_PATH', str(tmp_path)), patch.object(
            cups_module, 'cups', fake_cups, create=True
        ):
            wrapper = Cupswrapper(
                server='',
                device=self._sample_device(driver='', dev_id=21),
            )
            assert wrapper.install() is True
            fake_conn.addPrinter.assert_called_once_with(
                name=wrapper.name,
                info=wrapper.info,
                location=wrapper.location,
                device=wrapper.uri,
            )
            assert wrapper.is_driver_changed() is False

            # Removing existing printer cleans up md5 state file
            wrapper.printer_name = wrapper.name
            assert wrapper.remove() is True
            assert wrapper.is_driver_changed() is True

    def test_get_printer_id_handles_none_and_valid_entries(self):
        fake_cups = MagicMock()
        fake_conn = MagicMock()
        fake_conn.getPrinters.return_value = {
            'managed': {'printer-info': 'Ricoh__MP301__print__ricoh_7__77'},
            'malformed': {'printer-info': 'Ricoh__MP301__print__ricoh_7__notanint'},
            'unmanaged': {'printer-location': 'Room 1'},
        }
        fake_cups.Connection.return_value = fake_conn

        with patch.object(cups_module, 'cups', fake_cups, create=True):
            assert Cupswrapper.get_printer_id(None) == 0
            assert Cupswrapper.get_printer_id('') == 0
            assert Cupswrapper.get_printer_id('managed') == 77
            assert Cupswrapper.get_printer_id('malformed') == 0
            assert Cupswrapper.get_printer_id('unmanaged') == 0
            assert Cupswrapper.get_printer_id('missing') == 0

    def test_cupswrapper_connection_and_error_paths(self, tmp_path):
        import os

        import pytest

        fake_cups = MagicMock()
        fake_cups.IPPError = _FakeIPPError
        fake_conn = MagicMock()
        fake_cups.Connection.return_value = fake_conn

        with patch.object(cups_module, 'DEVICES_PATH', str(tmp_path)), patch.object(
            cups_module, 'cups', fake_cups, create=True
        ):
            wrapper = Cupswrapper(server='migas.example.org', device=self._sample_device(driver='', dev_id=33))
            assert wrapper.get_connection() is fake_conn
            assert wrapper.get_printers() == fake_conn.getPrinters.return_value
            assert wrapper.get_default() == fake_conn.getDefault.return_value
            Cupswrapper.set_default('HP_Printer')
            fake_conn.setDefault.assert_called_once_with('HP_Printer')

            fake_conn.addPrinter.side_effect = _FakeIPPError(500, 'IPP Failure')
            assert wrapper.install() is False

            fake_conn.addPrinter.side_effect = OSError('Disk error')
            assert wrapper.install() is False

            fake_conn.getPrinters.side_effect = _FakeIPPError(500, 'IPP Failure')
            with pytest.raises(RuntimeError):
                wrapper.get_printers()

            fake_conn.setDefault.side_effect = _FakeIPPError(500, 'IPP Failure')
            with pytest.raises(RuntimeError):
                Cupswrapper.set_default('HP_Printer')

            fake_conn.deletePrinter.side_effect = _FakeIPPError(404, 'Not found')
            wrapper.printer_name = 'HP_Printer'
            assert wrapper.remove() is False

            fake_cups.Connection.side_effect = RuntimeError('No CUPS daemon')
            with pytest.raises(RuntimeError):
                wrapper.get_connection()
            assert wrapper.install() is False
            assert wrapper.get_printers() == {}
            assert Cupswrapper.get_printer_id('HP_Printer') == 0
            with pytest.raises(RuntimeError):
                wrapper.get_default()
            with pytest.raises(RuntimeError):
                Cupswrapper.set_default('HP_Printer')

            # is_changed combines Printer.is_changed and is_driver_changed
            with patch.object(Cupswrapper.__bases__[0], 'is_changed', return_value=True):
                assert wrapper.is_changed() is True

            md5_path = wrapper.md5_file()
            os.makedirs(os.path.dirname(md5_path), exist_ok=True)
            with open(md5_path, 'w', encoding='utf-8') as f:
                f.write('abc')
            with patch('builtins.open', side_effect=OSError('read failed')):
                assert wrapper.is_driver_changed() is True
