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

import builtins
import gettext
import locale
import os

from .settings import LOCALE_PATH
from .utils.system import is_windows

builtins._ = gettext.gettext

__version__ = '5.0.0'
__author__ = 'Jose Antonio Chavarría'
__license__ = 'GPLv3'
__contact__ = 'fun.with@migasfree.org'
__homepage__ = 'https://github.com/migasfree/migasfree-client/'

# i18n
DOMAIN = 'migasfree'
gettext.install(DOMAIN, LOCALE_PATH)


def _detect_default_lang():
    if is_windows():
        try:
            import ctypes

            windll = ctypes.windll.kernel32
            return locale.windows_locale.get(windll.GetUserDefaultUILanguage(), 'C.UTF-8')
        except Exception:
            return 'C.UTF-8'

    try:
        detected = locale.getlocale()[0]
    except (ValueError, locale.Error):
        detected = None

    return detected or 'C.UTF-8'


if not os.environ.get('LANG'):
    os.environ['LANG'] = _detect_default_lang()

gettext.bindtextdomain(DOMAIN, LOCALE_PATH)
if hasattr(gettext, 'bind_textdomain_codeset'):
    gettext.bind_textdomain_codeset(DOMAIN, 'UTF-8')
gettext.textdomain(DOMAIN)

try:
    locale.bindtextdomain(DOMAIN, LOCALE_PATH)
    if hasattr(locale, 'bind_textdomain_codeset'):
        locale.bind_textdomain_codeset(DOMAIN, 'UTF-8')
    locale.textdomain(DOMAIN)
except AttributeError:
    pass
