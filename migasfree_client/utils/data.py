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

import configparser
import difflib
import errno
import os
import re

from .system import is_windows


def sanitize_path(value):
    """
    Sanitize a path to prevent directory traversal and remove invalid characters.
    """
    if value is None:
        return ''

    cleaned = re.sub(r'[\x00-\x1f\x7f]', '', str(value)).strip()
    if not cleaned:
        return ''

    # Strip Windows drive prefixes (e.g. C:)
    cleaned = re.sub(r'^[A-Za-z]:', '', cleaned)

    safe_parts = []
    for part in re.split(r'[/\\]+', cleaned):
        while '..' in part:
            part = part.replace('..', '')
        if not part or part in ('.', '..'):
            continue
        safe_parts.append(part)

    if not safe_parts:
        return ''

    if is_windows():
        return re.sub(r'[\\/:*?"<>|]', '_', '_'.join(safe_parts))

    return '/'.join(safe_parts).replace(':', '_')


def get_config(ini_file, section):
    """
    int/dict get_config(string ini_file, string section)
    """
    if not os.path.isfile(ini_file):
        return errno.ENOENT  # FILE_NOT_FOUND

    try:
        config = configparser.RawConfigParser()
        config.read(ini_file)

        return dict(config.items(section))
    except configparser.Error:
        return errno.ENOMSG  # INVALID_DATA


def remove_commented_lines(text):
    lines = text.split('\n')
    result = [line for line in lines if not re.match(r'^([^#]*)#(.*)$', line)]

    return '\n'.join(result)


def _bytes_to_str(data):
    """Convert bytes to string with UTF-8 encoding, fallback to str() on error."""
    if data is None:
        return ''
    if isinstance(data, bytes) and not isinstance(data, str):
        try:
            return str(data, encoding='utf8')
        except UnicodeDecodeError:
            return str(data)
    return data


def grep(string, list_strings):
    """
    http://casa.colorado.edu/~ginsbura/pygrep.htm
    py grep command
    sample command: grep("^x", dir())
    syntax: grep(regexp_string, list_of_strings_to_search)
    """
    expr = re.compile(string)
    return [elem for elem in list_strings if expr.match(elem)]


def compare_lists(a, b):
    """
    list compare_lists(list a, list b)
    returns ordered diff list
    """
    _a = sorted(x.decode('utf-8', errors='replace') if isinstance(x, bytes) else str(x) for x in a)
    _b = sorted(x.decode('utf-8', errors='replace') if isinstance(x, bytes) else str(x) for x in b)
    _result = [line for line in difflib.unified_diff(_a, _b, n=0) if not line.startswith(('+++', '---', '@@'))]

    return sorted(_result)


def cast_to_bool(value, default=False):
    if str(value).lower() in ['false', 'off', 'no', 'n', '0']:
        return False

    if str(value).lower() in ['true', 'on', 'yes', 'y', '1']:
        return True

    return default


def escape_quotes(text):
    return text.replace('"', '\\"')
