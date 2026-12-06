# Copyright (c) 2021-2026 Jose Antonio Chavarría <jachavar@gmail.com>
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

with contextlib.suppress(ImportError):
    import cups

from ..settings import DEVICES_PATH
from ..utils import md5sum, sanitize_path, write_file
from .printer import Printer

__author__ = 'Jose Antonio Chavarría'
__license__ = 'GPLv3'
logger = logging.getLogger('migasfree_client')


@Printer.register('Cupswrapper')
class Cupswrapper(Printer):
    def __init__(self, server='', device=None):
        self.platform = 'linux'  # sys.platform value
        super().__init__(server, device)

    def load_device(self, device):
        super().load_device(device)
        if self.conn and self.conn.get('CUPSWRAPPER'):
            self.uri = f'{self.conn["CUPSWRAPPER"]}:{self.uri}'

        return self

    def get_connection(self):
        try:
            return cups.Connection()
        except RuntimeError as e:
            raise RuntimeError from e
        except NameError as e:
            raise NameError from e

    def install(self):
        self.remove()

        if self.driver and not os.path.isfile(self.driver):
            logger.error('PPD driver file not found: %s', self.driver)
            return False

        try:
            conn = cups.Connection()
        except (RuntimeError, NameError):
            return False

        try:
            if self.driver:
                conn.addPrinter(
                    name=self.name, filename=self.driver, info=self.info, location=self.location, device=self.uri
                )
            else:
                conn.addPrinter(name=self.name, info=self.info, location=self.location, device=self.uri)
            conn.acceptJobs(self.name)
            conn.enablePrinter(self.name)
        except cups.IPPError as e:
            (status, description) = e.args
            logger.error('CUPS Error: %s (%s)', status, description)
            return False
        except (OSError, RuntimeError) as e:
            logger.error('CUPS Error installing %s: %s', self.name, e)
            return False

        driver_md5 = md5sum(self.driver) if self.driver else ''
        write_file(self.md5_file(), driver_md5)

        return True

    def remove(self):
        if self.printer_name:
            try:
                Cupswrapper.delete(self.printer_name)
            except RuntimeError:
                return False

            _md5file = self.md5_file()
            if os.path.exists(_md5file):
                with contextlib.suppress(OSError):
                    os.remove(_md5file)
            return True

        return False

    @staticmethod
    def delete(name):
        try:
            conn = cups.Connection()
        except (RuntimeError, NameError) as e:
            raise RuntimeError from e

        try:
            conn.deletePrinter(name)
        except cups.IPPError as e:
            raise RuntimeError from e

    def is_changed(self):
        return super().is_changed() or self.is_driver_changed()

    def is_driver_changed(self):
        _md5file = self.md5_file()
        if not os.path.exists(_md5file):
            return True

        if self.driver and not os.path.isfile(self.driver):
            return True

        try:
            with open(_md5file, encoding='utf_8') as handle:
                _md5 = handle.read().strip()
        except OSError:
            return True

        current_md5 = md5sum(self.driver) if self.driver else ''
        return current_md5 != _md5

    @staticmethod
    def get_printer_id(name):
        if not name:
            return 0

        try:
            conn = cups.Connection()
        except (RuntimeError, NameError):
            return 0

        printers = conn.getPrinters()
        if name in printers:
            parts = printers[name].get('printer-info', '').split('__')
            if len(parts) == 5:
                with contextlib.suppress(ValueError):
                    return int(parts[4])

        return 0

    def get_printers(self):
        try:
            conn = cups.Connection()
        except (RuntimeError, NameError):
            return {}

        try:
            return conn.getPrinters()
        except cups.IPPError as e:
            raise RuntimeError from e

    def get_default(self):
        try:
            conn = cups.Connection()
        except (RuntimeError, NameError) as e:
            raise RuntimeError from e

        return conn.getDefault()

    @staticmethod
    def set_default(name):
        try:
            conn = cups.Connection()
        except (RuntimeError, NameError) as e:
            raise RuntimeError from e

        try:
            conn.setDefault(name)
        except (RuntimeError, cups.IPPError) as e:
            raise RuntimeError from e

    def md5_file(self):
        safe_server = sanitize_path(self.server) or 'localhost'
        return os.path.join(DEVICES_PATH, safe_server, f'{self.logical_id}.md5')
