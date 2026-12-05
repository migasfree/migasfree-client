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
import errno
import json
import logging
import os
import re
import sys
import uuid

from .. import settings
from .data import get_config, remove_commented_lines
from .fs import read_file, write_file
from .process import execute
from .system import get_distro_project, get_hostname, is_linux, is_windows

logger = logging.getLogger('migasfree_client')


def process_is_active(pid):
    if is_linux():
        try:
            return os.getsid(pid) != -1
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False

    import psutil

    return any(proc.pid == pid for proc in psutil.process_iter())


_LOCK_HANDLES = {}


def check_lock_file(cmd, lock_file):
    """
    Acquires an exclusive advisory kernel lock on lock_file.
    If another process holds the lock, logs a warning and exits with errno.EPERM.
    Writes current PID to the lock file.
    """
    lock_file = os.path.abspath(lock_file)
    if lock_file in _LOCK_HANDLES:
        return _LOCK_HANDLES[lock_file]

    lock_dir = os.path.dirname(lock_file)
    if lock_dir and not os.path.exists(lock_dir):
        with contextlib.suppress(OSError):
            os.makedirs(lock_dir, exist_ok=True)

    open_flags = os.O_RDWR | os.O_CREAT
    if is_windows() and hasattr(os, 'O_BINARY'):
        open_flags |= os.O_BINARY

    try:
        fd = os.open(lock_file, open_flags, 0o644)
    except OSError as exc:
        logger.error(f'Cannot open lock file {lock_file}: {exc}')
        sys.exit(errno.EPERM)

    lock_failed = False
    try:
        if is_windows():
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        err = getattr(exc, 'errno', None)
        deadlock_err = getattr(errno, 'EDEADLK', 36)
        if err in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, deadlock_err):
            lock_failed = True
        else:
            with contextlib.suppress(OSError):
                os.close(fd)
            raise

    if lock_failed:
        _pid = None
        try:
            with open(lock_file, encoding='utf-8') as _file:
                _content = _file.read().strip()
                if _content.isdigit():
                    _pid = int(_content)
        except Exception:
            pass

        with contextlib.suppress(OSError):
            os.close(fd)

        import gettext

        _ = gettext.gettext
        if _pid:
            logger.warning(_('Another instance of %(cmd)s is running: %(pid)d') % {'cmd': cmd, 'pid': _pid})
        else:
            logger.warning(_('Another instance of %(cmd)s is running') % {'cmd': cmd})
        sys.exit(errno.EPERM)

    with contextlib.suppress(OSError):
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, f'{os.getpid()}\n'.encode())
        if hasattr(os, 'fsync'):
            os.fsync(fd)

    _LOCK_HANDLES[lock_file] = fd
    return fd


def release_lock_file(lock_file):
    """
    Releases the kernel lock on lock_file and closes the file descriptor.

    The lock file is intentionally kept on disk (not unlinked) to avoid a
    TOCTOU race condition on Unix where unlinking the inode lets a new
    process create a second inode and acquire a concurrent lock.
    """
    lock_file = os.path.abspath(lock_file)
    fd = _LOCK_HANDLES.pop(lock_file, None)
    if fd is not None:
        try:
            with contextlib.suppress(OSError):
                os.ftruncate(fd, 0)
            if is_windows():
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            with contextlib.suppress(OSError):
                os.close(fd)


def get_mfc_project():
    _config = get_config(settings.CONF_FILE, 'client')
    if isinstance(_config, dict) and 'project' in _config:
        return _config.get('project')

    return get_distro_project()  # if not set


def get_mfc_computer_name():
    _config = get_config(settings.CONF_FILE, 'client')
    if isinstance(_config, dict) and 'computer_name' in _config:
        return _config.get('computer_name')

    return get_hostname()  # if not set


def get_smbios_version():
    if is_windows():
        _ret, _out, _ = execute('wmic bios get smbiosbiosversion', interactive=False)
        if _ret == 0 and _out:
            _lines = [line.strip() for line in _out.splitlines() if line.strip()]
            if len(_lines) > 1:
                try:
                    return tuple(int(x) for x in _lines[1].split('.'))
                except (ValueError, IndexError):
                    pass
        return 0, 0

    _cmd = 'LC_ALL=C dmidecode -t 0 | grep SMBIOS | grep present'
    if hasattr(os, 'geteuid') and os.geteuid() != 0:
        _cmd = 'LC_ALL=C sudo dmidecode -t 0 | grep SMBIOS | grep present'
    try:
        _ret, _smbios, _ = execute(_cmd, interactive=False)
    except OSError:
        return 0, 0
    if _ret != 0 or _smbios == '' or _smbios is None:
        return 0, 0

    try:
        _smbios = _smbios.split()[1]  # expected: "SMBIOS x.x present."
        return tuple(int(x) for x in _smbios.split('.'))
    except (ValueError, IndexError):
        return 0, 0


def get_uuid_from_mac():
    from .. import network

    return f'00000000-0000-0000-0000-{network.get_first_mac()}'


def get_hardware_uuid():
    _uuid_format = '%s%s%s%s-%s%s-%s%s-%s-%s'

    if is_windows():
        _ret, _out, _ = execute('wmic csproduct get uuid', interactive=False)
        if _ret == 0 and _out:
            _lines = [line.strip() for line in _out.splitlines() if line.strip()]
            _uuid = _lines[1] if len(_lines) > 1 else ''
        else:
            _uuid = ''
    else:
        _uuid = ''
        dmi_uuid_path = '/sys/class/dmi/id/product_uuid'
        if os.path.isfile(dmi_uuid_path):
            with contextlib.suppress(OSError), open(dmi_uuid_path, encoding='utf-8') as f_dmi:
                _uuid = f_dmi.read().strip()

        if not _uuid:
            _cmd = ['dmidecode', '--string', 'system-uuid']
            if hasattr(os, 'geteuid') and os.geteuid() != 0:
                _cmd = ['sudo', *_cmd]
            try:
                _ret, _uuid, _ = execute(_cmd, interactive=False)
            except OSError:
                _uuid = ''

    _uuid = remove_commented_lines(_uuid)
    _uuid = _uuid.strip()
    if _uuid == '' or _uuid is None:
        return get_uuid_from_mac()

    try:
        _byte_array = uuid.UUID(_uuid).hex
    except ValueError:
        return get_uuid_from_mac()

    if get_smbios_version() >= (2, 6):
        _ms_uuid = _uuid_format % (
            _byte_array[0:2],
            _byte_array[2:4],
            _byte_array[4:6],
            _byte_array[6:8],
            _byte_array[8:10],
            _byte_array[10:12],
            _byte_array[12:14],
            _byte_array[14:16],
            _byte_array[16:20],
            _byte_array[20:32],
        )
    else:
        _ms_uuid = _uuid_format % (
            _byte_array[6:8],
            _byte_array[4:6],
            _byte_array[2:4],
            _byte_array[0:2],
            _byte_array[10:12],
            _byte_array[8:10],
            _byte_array[14:16],
            _byte_array[12:14],
            _byte_array[16:20],
            _byte_array[20:32],
        )

    _ms_uuid = _ms_uuid.upper()

    if _ms_uuid == '03000200-0400-0500-0006-000700080009':  # ASRock
        _ms_uuid = get_uuid_from_mac()

    return _ms_uuid


def get_mfc_release():
    from .. import __version__

    return __version__


def get_trait(prefix, key=None, state='after'):
    if state not in ['before', 'after']:
        return None

    data = json.loads(read_file(settings.TRAITS_FILE))
    data = data[state]

    if prefix:
        ret = list(filter(lambda item: item['prefix'] == prefix, data))
        if key:
            ret = [item.get(key) for item in ret]
        if len(ret) == 1:
            return ret[0]

        return ret

    return None


def trait_value_exists(prefix, value, state='after'):
    result = get_trait(prefix, 'value', state)

    if isinstance(result, list):
        return value in result

    return result == value


def migrate_legacy_server_config(conf_file):
    """Rewrite conf_file merging legacy Protocol/Port keys into Server.

    Detects uncommented Protocol and/or Port keys in the [client] section,
    builds the new unified Server URL, updates the Server line, and comments
    out the obsolete keys in-place preserving all other content and comments.

    Returns the new Server URL string if migration was performed, '' otherwise.
    """
    if not os.path.isfile(conf_file):
        return ''

    try:
        with open(conf_file, encoding='utf-8') as fh:
            content = fh.read()
    except OSError:
        return ''

    _pat = r'^(?![ \t]*#)[ \t]*{key}[ \t]*=[ \t]*(.+)$'

    server_m = re.search(_pat.format(key='Server'), content, re.IGNORECASE | re.MULTILINE)
    protocol_m = re.search(_pat.format(key='Protocol'), content, re.IGNORECASE | re.MULTILINE)
    port_m = re.search(_pat.format(key='Port'), content, re.IGNORECASE | re.MULTILINE)

    if not (protocol_m or port_m):
        return ''  # nothing to migrate

    server = server_m.group(1).strip() if server_m else 'localhost'
    protocol = protocol_m.group(1).strip() if protocol_m else 'https'
    port = port_m.group(1).strip() if port_m else ''

    new_server = f'{protocol}://{server}' if '://' not in server else server

    host_part = new_server.split('://', 1)[1]
    if port and f':{port}' not in host_part:
        new_server = f'{new_server}:{port}'

    new_content = content

    if server_m:
        new_content = re.sub(
            r'^((?![ \t]*#)[ \t]*Server[ \t]*=[ \t]*)(.+)$',
            lambda m: f'{m.group(1)}{new_server}',
            new_content,
            count=1,
            flags=re.IGNORECASE | re.MULTILINE,
        )
    else:
        new_content = re.sub(
            r'(\[client\])',
            f'\\1\nServer = {new_server}',
            new_content,
            count=1,
            flags=re.IGNORECASE,
        )

    for key in ('Protocol', 'Port'):
        new_content = re.sub(
            r'^((?![ \t]*#)([ \t]*' + key + r'[ \t]*=.+))$',
            r'# \2  # migrated to Server',
            new_content,
            flags=re.IGNORECASE | re.MULTILINE,
        )

    if new_content == content:
        return ''

    if write_file(conf_file, new_content):
        logger.info('Migrated legacy config: Server = %s in %s', new_server, conf_file)
        return new_server

    logger.warning('Could not write migrated config to %s', conf_file)
    return ''
