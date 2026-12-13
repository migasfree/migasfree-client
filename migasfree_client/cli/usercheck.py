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

import contextlib
import gettext
import json
import os
import re
import subprocess
import sys
from typing import ClassVar

from ..command import MigasFreeCommand
from ..utils import ALL_OK, is_linux, is_windows

__author__ = 'Jose Antonio Chavarría <jachavar@gmail.com>'
__license__ = 'GPLv3'
__all__ = ['MigasFreeUserCheck']

_ = gettext.gettext

PAM_PROMPT_ECHO_OFF = 1
PAM_SUCCESS = 0
PAM_CONV_ERR = 19
PAM_DISALLOW_NULL_AUTHTOK = 0x0001
_SUDOERS_ALL_RE = re.compile(r'\(ALL(?:\s*:\s*ALL)?\)\s+(?:(?:NO)?PASSWD:\s+)?ALL\b')


class MigasFreeUserCheck(MigasFreeCommand):
    def __init__(self):
        super().__init__()

    @staticmethod
    def _is_valid_username(username):
        return bool(username) and isinstance(username, str) and not username.startswith('-') and '\x00' not in username

    @staticmethod
    def _pam_auth(username, password):
        """Authenticate username/password via PAM (pam_authenticate + pam_acct_mgmt)."""
        import ctypes
        import ctypes.util

        if not MigasFreeUserCheck._is_valid_username(username) or not password:
            return False
        if isinstance(password, str) and '\x00' in password:
            return False

        pam_path = ctypes.util.find_library('pam')
        libc_path = ctypes.util.find_library('c')
        if not pam_path or not libc_path:
            return False
        try:
            libpam = ctypes.CDLL(pam_path)
            libc = ctypes.CDLL(libc_path)
        except OSError:
            return False

        libc.calloc.restype = ctypes.c_void_p
        libc.calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
        libc.strdup.restype = ctypes.c_void_p
        libc.strdup.argtypes = [ctypes.c_char_p]
        libc.free.restype = None
        libc.free.argtypes = [ctypes.c_void_p]

        class PamHandle(ctypes.Structure):
            pass

        class PamMessage(ctypes.Structure):
            _fields_: ClassVar = [('msg_style', ctypes.c_int), ('msg', ctypes.c_char_p)]

        class PamResponse(ctypes.Structure):
            _fields_: ClassVar = [('resp', ctypes.c_void_p), ('resp_retcode', ctypes.c_int)]

        conv_func_type = ctypes.CFUNCTYPE(
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.POINTER(PamMessage)),
            ctypes.POINTER(ctypes.POINTER(PamResponse)),
            ctypes.c_void_p,
        )

        class PamConv(ctypes.Structure):
            _fields_: ClassVar = [
                ('conv', conv_func_type),
                ('appdata_ptr', ctypes.c_void_p),
            ]

        def conversation(num_msg, msg, resp, appdata_ptr):
            resp_buf = None
            allocated = []
            try:
                if num_msg <= 0:
                    return PAM_CONV_ERR
                resp_buf = libc.calloc(num_msg, ctypes.sizeof(PamResponse))
                if not resp_buf:
                    return PAM_CONV_ERR
                response = ctypes.cast(resp_buf, ctypes.POINTER(PamResponse))
                for i in range(num_msg):
                    pm = msg[i].contents
                    response[i].resp_retcode = 0
                    response[i].resp = None
                    if pm.msg_style == PAM_PROMPT_ECHO_OFF:
                        pwd_bytes = password.encode('utf-8') if isinstance(password, str) else password
                        dup_ptr = libc.strdup(pwd_bytes)
                        if not dup_ptr:
                            for ptr in allocated:
                                libc.free(ptr)
                            libc.free(resp_buf)
                            return PAM_CONV_ERR
                        allocated.append(dup_ptr)
                        response[i].resp = dup_ptr
                resp[0] = response
                return PAM_SUCCESS
            except Exception:
                for ptr in allocated:
                    with contextlib.suppress(Exception):
                        libc.free(ptr)
                if resp_buf:
                    with contextlib.suppress(Exception):
                        libc.free(resp_buf)
                return PAM_CONV_ERR

        pam_start = libpam.pam_start
        pam_start.restype = ctypes.c_int
        pam_start.argtypes = [
            ctypes.c_char_p,
            ctypes.c_char_p,
            ctypes.POINTER(PamConv),
            ctypes.POINTER(ctypes.POINTER(PamHandle)),
        ]

        pam_authenticate = libpam.pam_authenticate
        pam_authenticate.restype = ctypes.c_int
        pam_authenticate.argtypes = [ctypes.POINTER(PamHandle), ctypes.c_int]

        pam_acct_mgmt = getattr(libpam, 'pam_acct_mgmt', None)
        if pam_acct_mgmt is not None:
            pam_acct_mgmt.restype = ctypes.c_int
            pam_acct_mgmt.argtypes = [ctypes.POINTER(PamHandle), ctypes.c_int]

        pam_end = libpam.pam_end
        pam_end.restype = ctypes.c_int
        pam_end.argtypes = [ctypes.POINTER(PamHandle), ctypes.c_int]

        handle = ctypes.POINTER(PamHandle)()
        conv = PamConv(conv_func_type(conversation), 0)
        u_enc = username.encode('utf-8')

        retval = pam_start(b'sudo', u_enc, ctypes.byref(conv), ctypes.byref(handle))
        if retval == PAM_SUCCESS:
            retval = pam_authenticate(handle, PAM_DISALLOW_NULL_AUTHTOK)
            if retval == PAM_SUCCESS and pam_acct_mgmt is not None:
                retval = pam_acct_mgmt(handle, PAM_DISALLOW_NULL_AUTHTOK)
            pam_end(handle, retval)

        return retval == PAM_SUCCESS

    @classmethod
    def _authenticate_linux(cls, username, password):
        """
        Verify Linux user credentials without relying on `sudo -v` (which can be
        bypassed by root UID or NOPASSWD rules and can authenticate the caller instead
        of the target user).
        """
        import pwd

        if not cls._is_valid_username(username) or not password:
            return False

        if cls._pam_auth(username, password):
            return True

        # When invoked as an unprivileged user checking *another* local user,
        # unix_chkpwd denies reading /etc/shadow via libpam directly; setuid `su`
        # verifies the target user's password via PAM (never triggered when uid/euid == 0,
        # where pam_rootok.so would skip password checks).
        euid = os.geteuid()
        ruid = os.getuid()
        if euid != 0 and ruid != 0:
            cur_user = None
            with contextlib.suppress(KeyError):
                cur_user = pwd.getpwuid(euid).pw_name
            if username != cur_user:
                try:
                    env = os.environ.copy()
                    env['LC_ALL'] = 'C'
                    input_bytes = password.encode('utf-8') + b'\n' if isinstance(password, str) else password + b'\n'
                    proc = subprocess.run(
                        ['su', '-c', 'true', '--', username],
                        input=input_bytes,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        env=env,
                        timeout=15,
                    )
                    return proc.returncode == 0
                except Exception:
                    return False

        return False

    @classmethod
    def _is_linux_privileged(cls, username):
        """Determine whether an already-authenticated Linux user has admin privileges."""
        import grp
        import pwd

        if not cls._is_valid_username(username):
            return False

        try:
            user_pw = pwd.getpwnam(username)
        except KeyError:
            user_pw = None

        if user_pw is not None and user_pw.pw_uid == 0:
            return True

        admin_groups = ('sudo', 'wheel', 'root')
        target_gids = set()
        for gname in admin_groups:
            with contextlib.suppress(KeyError):
                target_gids.add(grp.getgrnam(gname).gr_gid)

        if user_pw is not None and target_gids:
            user_gids = {user_pw.pw_gid}
            if hasattr(os, 'getgrouplist'):
                with contextlib.suppress(OSError):
                    user_gids.update(os.getgrouplist(username, user_pw.pw_gid))
            for g in grp.getgrall():
                if username in g.gr_mem:
                    user_gids.add(g.gr_gid)
            if target_gids & user_gids:
                return True

        # Check direct full-sudoers rules (e.g. AD/LDAP users) when running as root
        if os.geteuid() == 0 and os.path.isfile('/usr/bin/sudo'):
            try:
                env = os.environ.copy()
                env['LC_ALL'] = 'C'
                proc = subprocess.run(
                    ['/usr/bin/sudo', '-n', '-l', '-U', username],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=env,
                    timeout=10,
                )
                if proc.returncode == 0:
                    output = proc.stdout.decode('utf-8', errors='replace')
                    if _SUDOERS_ALL_RE.search(output):
                        return True
            except Exception:
                pass

        return False

    def run(self, args=None):
        super().run(args, init_command=False, show_config=False)

        username = args.user
        password = self._resolve_password(args, allow_prompt=True)
        if password is None:
            password = ''

        authenticated = False
        is_privileged = False
        groups = []
        error_msg = None
        os_platform = sys.platform

        if is_windows():
            os_platform = 'Windows'
            if self._is_valid_username(username) and password:
                try:
                    import win32net
                    import win32security

                    domain = os.environ.get('USERDOMAIN', '')
                    token = None
                    try:
                        token = win32security.LogonUser(
                            username,
                            domain,
                            password,
                            win32security.LOGON32_LOGON_NETWORK,
                            win32security.LOGON32_PROVIDER_DEFAULT,
                        )
                        authenticated = True
                    except win32security.error as e:
                        authenticated = False
                        error_msg = str(e)

                    if authenticated and token is not None:
                        imp_token = None
                        try:
                            admin_sid = win32security.CreateWellKnownSid(
                                win32security.WinBuiltinAdministratorsSid,
                                None,
                            )
                            imp_token = win32security.DuplicateToken(token, win32security.SecurityImpersonation)
                            is_privileged = bool(win32security.CheckTokenMembership(imp_token, admin_sid))
                        except Exception:
                            is_privileged = False
                        finally:
                            if imp_token is not None:
                                with contextlib.suppress(Exception):
                                    imp_token.Close()
                            with contextlib.suppress(Exception):
                                token.Close()

                        # Try to retrieve local groups
                        try:
                            local_groups = win32net.NetUserGetLocalGroups(None, username)
                            groups.extend(local_groups)
                            global_groups = win32net.NetUserGetGroups(None, username)
                            groups.extend([g[0] for g in global_groups])
                        except Exception:
                            pass
                except Exception as e:
                    authenticated = False
                    is_privileged = False
                    error_msg = str(e)

        elif is_linux():
            os_platform = 'Linux'
            import grp
            import pwd

            if self._is_valid_username(username):
                try:
                    user_pw = pwd.getpwnam(username)
                    with contextlib.suppress(KeyError):
                        groups.append(grp.getgrgid(user_pw.pw_gid).gr_name)
                    for g in grp.getgrall():
                        if username in g.gr_mem and g.gr_name not in groups:
                            groups.append(g.gr_name)
                except KeyError:
                    pass

                authenticated = self._authenticate_linux(username, password)
                if authenticated:
                    is_privileged = self._is_linux_privileged(username)

        if self._quiet:
            response = {
                'authenticated': authenticated,
                'is_privileged': is_privileged,
                'username': username,
                'platform': os_platform.lower(),
                'groups': groups,
            }
            if error_msg:
                response['error'] = error_msg
            self.console.print(json.dumps(response), soft_wrap=True, markup=False)
        else:
            self.console.print()
            self.console.print(
                _('USER AUTHENTICATION STATUS')
                + '\n'
                + '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━',
                style='bold cyan',
            )

            label_username = _('Username:')
            label_platform = _('Platform:')
            label_auth = _('Authenticated:')
            label_priv = _('Privileges:')
            label_groups = _('Groups:')
            label_error = _('Error Details:')

            # Find max length of labels for perfect alignment
            max_len = (
                max(len(label_username), len(label_platform), len(label_auth), len(label_priv), len(label_groups)) + 2
            )

            self.console.print(f'{label_username:<{max_len}} {username}')
            self.console.print(f'{label_platform:<{max_len}} {os_platform.lower()}')

            auth_status = (
                '[bold green]' + _('[YES] Success') + '[/bold green]'
                if authenticated
                else '[bold red]' + _('[NO] Failed') + '[/bold red]'
            )
            self.console.print(f'{label_auth:<{max_len}} {auth_status}')

            priv_status = (
                '[bold green]' + _('[YES] Administrative Access') + '[/bold green]'
                if is_privileged
                else '[bold yellow]' + _('[NO] Standard Access') + '[/bold yellow]'
            )
            self.console.print(f'{label_priv:<{max_len}} {priv_status}')

            self.console.print(f'{label_groups:<{max_len}} {", ".join(groups)}')
            if error_msg:
                self.console.print(f'{label_error:<{max_len}} {error_msg}', style='red')
            self.console.print()

        sys.exit(ALL_OK)
