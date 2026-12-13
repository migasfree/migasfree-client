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

import socket
import struct

import netifaces

__author__ = 'Jose Antonio Chavarría'
__license__ = 'GPLv3'

# http://bytes.com/topic/python/answers/504342-struct-unpack-64-bit-platforms


def get_iface_mask(iface):
    """
    string get_iface_mask(string)
    returns a dotted-quad string
    """
    _addresses = netifaces.ifaddresses(iface)
    if netifaces.AF_INET in _addresses:
        return _addresses[netifaces.AF_INET][0]['netmask']

    return ''


def get_iface_address(iface):
    """
    string get_iface_address(string)
    returns a dotted-quad string
    """
    _addresses = netifaces.ifaddresses(iface)
    if netifaces.AF_INET in _addresses:
        return _addresses[netifaces.AF_INET][0]['addr']

    return ''


def get_iface_net(iface):
    """
    string get_iface_net(string)
    returns a dotted-quad string
    """
    addr = get_iface_address(iface)
    mask = get_iface_mask(iface)
    if not addr or not mask:
        return ''

    try:
        iface_address = struct.unpack('=L', socket.inet_aton(addr))[0]
        iface_mask = struct.unpack('=L', socket.inet_aton(mask))[0]
    except OSError:
        return ''

    return socket.inet_ntoa(struct.pack('=L', iface_address & iface_mask))


def get_iface_cidr(iface):
    """
    int get_iface_cidr(string)
    returns an integer number between 0 and 32
    """
    mask = get_iface_mask(iface)
    if not mask:
        return 0

    try:
        bin_str = bin(struct.unpack('=L', socket.inet_aton(mask))[0])[2:]
    except OSError:
        return 0

    cidr = 0
    for c in bin_str:
        if c == '1':
            cidr += 1

    return cidr


def get_gateway():
    """
    string get_gateway(void)
    reads the default gateway directly from /proc
    from http://stackoverflow.com/questions/2761829/
        python-get-default-gateway-for-a-local-interface-ip-address-in-linux
    """
    try:
        with open('/proc/net/route') as fh:
            for line in fh:
                fields = line.strip().split()
                if len(fields) < 4:
                    continue
                if fields[1] != '00000000' or not int(fields[3], 16) & 2:
                    continue

                return socket.inet_ntoa(struct.pack('=L', int(fields[2], 16)))
    except (OSError, ValueError):
        return None

    return None


def get_interfaces():
    _interfaces = netifaces.interfaces()
    if 'lo' in _interfaces:
        _interfaces.remove('lo')  # loopback interface is not interesting

    result = []
    for iface in _interfaces:
        try:
            addr = get_iface_address(iface)
        except (KeyError, IndexError, OSError, ValueError):
            addr = ''
        if addr.startswith('127.'):
            continue
        result.append(iface)

    return result


def get_ifname():
    """
    string get_ifname(void)
    """
    _ret = ''
    _interfaces = get_interfaces()
    for _interface in _interfaces:
        if get_iface_address(_interface) != '':
            _ret = _interface
            break

    return _ret


def get_network_info():
    """
    dict get_network_info(void)
    """
    _ifname = get_ifname()
    if not _ifname:
        return {}

    net = get_iface_net(_ifname)
    cidr = get_iface_cidr(_ifname)
    return {
        'ip': get_iface_address(_ifname),
        'netmask': get_iface_mask(_ifname),
        'net': f'{net}/{cidr}' if net else '',
    }


def get_mac(iface):
    _address = netifaces.ifaddresses(iface)
    link_addrs = _address.get(netifaces.AF_LINK, [])
    if not link_addrs:
        return ''
    return link_addrs[0].get('addr', '')


def get_first_mac():
    for iface in get_interfaces():
        try:
            mac = get_mac(iface)
        except (KeyError, IndexError, ValueError):
            continue
        if mac:
            return mac.replace(':', '').upper()
    return ''
