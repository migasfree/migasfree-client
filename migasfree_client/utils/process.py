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
import gettext
import json
import logging
import os
import select
import signal
import subprocess
import sys
import time

from .. import settings
from .data import _bytes_to_str
from .system import is_linux, is_windows

_ = gettext.gettext
logger = logging.getLogger('migasfree_client')
ALL_OK = 0 if is_windows() else os.EX_OK
DEFAULT_EXECUTE_TIMEOUT = 1800
_UNSET = object()


def _create_subprocess(cmd, capture_output=True, input_data=None, **kwargs):
    """Create a subprocess with platform-specific settings.

    Args:
        cmd: Command string or list to execute. Using a list forces shell=False for safety.
        capture_output: If True, capture stdout/stderr; if False, let them inherit

    Returns:
        subprocess.Popen instance
    """
    is_shell = isinstance(cmd, str)
    common_args: dict = {'shell': is_shell}

    if is_linux() and is_shell and os.path.exists('/bin/bash'):
        common_args['executable'] = '/bin/bash'

    if capture_output:
        common_args['stdout'] = subprocess.PIPE
        common_args['stderr'] = subprocess.PIPE

    if input_data is not None:
        common_args['stdin'] = subprocess.PIPE

    if kwargs:
        common_args.update(kwargs)

    return subprocess.Popen(cmd, **common_args)


def _emit_output_chunk(chunk):
    if not chunk or chunk == '\n':
        return

    if getattr(settings, 'JSON_OUTPUT', False):
        for line in chunk.splitlines():
            if line.strip():
                sys.stdout.write(json.dumps({'type': 'log', 'stage': 'pms', 'message': line}) + '\n')
        sys.stdout.flush()
    else:
        sys.stdout.write(chunk)
        sys.stdout.flush()

    logger.info(chunk)


def _stream_output_nonblocking(process, timeout=None):
    """Stream process stdout in real time while draining stderr to avoid pipe deadlocks.

    On Linux, uses non-blocking I/O with fcntl and select over both stdout and stderr.
    On Windows, uses background reader threads with thread-safe queues to avoid spinloops.

    Returns:
        Tuple of (stdout_str, stderr_str)
    """
    output_buffer = ''
    error_buffer = ''
    deadline = (time.monotonic() + timeout) if timeout is not None else None

    if is_windows():
        import queue
        import threading

        line_queue = queue.Queue()
        stderr_chunks = []

        def _reader(stream, is_err=False):
            try:
                for line in iter(stream.readline, b''):
                    if is_err:
                        stderr_chunks.append(line)
                    else:
                        line_queue.put(line)
            except (OSError, ValueError):
                pass
            finally:
                if not is_err:
                    line_queue.put(None)

        threads = []
        if process.stdout is not None:
            t_out = threading.Thread(target=_reader, args=(process.stdout, False))
            t_out.daemon = True
            t_out.start()
            threads.append(t_out)
        else:
            line_queue.put(None)

        if process.stderr is not None:
            t_err = threading.Thread(target=_reader, args=(process.stderr, True))
            t_err.daemon = True
            t_err.start()
            threads.append(t_err)

        while True:
            wait_time = 0.1
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(getattr(process, 'args', ''), timeout)
                wait_time = min(0.1, remaining)
            try:
                line_bytes = line_queue.get(timeout=wait_time)
            except queue.Empty:
                if process.poll() is not None and all(not t.is_alive() for t in threads) and line_queue.empty():
                    break
                continue

            if line_bytes is None:
                break

            chunk = _bytes_to_str(line_bytes)
            if chunk:
                _emit_output_chunk(chunk)
                output_buffer = f'{output_buffer}{chunk}'

        for t in threads:
            t.join(timeout=1.0)
        error_buffer = _bytes_to_str(b''.join(stderr_chunks))
    else:
        import fcntl

        stdout_fd = process.stdout.fileno() if process.stdout is not None else None
        stderr_fd = process.stderr.fileno() if process.stderr is not None else None
        fds = [fd for fd in (stdout_fd, stderr_fd) if fd is not None]

        for fd in fds:
            fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) | os.O_NONBLOCK)

        while fds:
            wait_time = 0.1
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(getattr(process, 'args', ''), timeout)
                wait_time = min(0.1, remaining)
            try:
                readx, _, _ = select.select(fds, [], [], wait_time)
            except OSError:
                break

            if not readx:
                if process.poll() is not None:
                    break
                continue

            for fd in readx:
                try:
                    raw = os.read(fd, 4096)
                except BlockingIOError:
                    continue
                except OSError:
                    fds.remove(fd)
                    continue

                if not raw:
                    fds.remove(fd)
                    continue

                chunk = _bytes_to_str(raw)
                if fd == stdout_fd:
                    if chunk:
                        _emit_output_chunk(chunk)
                        output_buffer = f'{output_buffer}{chunk}'
                else:
                    error_buffer = f'{error_buffer}{chunk}'

    return output_buffer, error_buffer


def execute(cmd, verbose=False, interactive=True, input_data=None, timeout=_UNSET, **kwargs):
    """Execute a shell command.

    Args:
        cmd: Command string or list to execute. Using a list forces shell=False for safety.
        verbose: If True, print command and output
        interactive: If True, let output inherit to terminal; if False, capture it
        input_data: Optional string to send to stdin
        timeout: Maximum execution time in seconds (defaults to DEFAULT_EXECUTE_TIMEOUT when non-interactive,
            None when interactive; <= 0 disables timeout)

    Returns:
        Tuple of (returncode, stdout, stderr)
    """
    if verbose:
        logger.info(' '.join(cmd) if isinstance(cmd, (list, tuple)) else cmd)

    if timeout is _UNSET:
        effective_timeout = None if interactive else DEFAULT_EXECUTE_TIMEOUT
    elif timeout is None or timeout <= 0:
        effective_timeout = None
    else:
        effective_timeout = timeout

    if effective_timeout is not None and is_linux() and 'start_new_session' not in kwargs:
        kwargs['start_new_session'] = True

    process = _create_subprocess(cmd, capture_output=not interactive, input_data=input_data, **kwargs)
    output_buffer = ''
    error_buffer = ''
    deadline = (time.monotonic() + effective_timeout) if effective_timeout is not None else None

    if input_data and isinstance(input_data, str):
        input_data = input_data.encode('utf-8')

    try:
        if not interactive and verbose:
            if input_data is not None and process.stdin is not None:
                with contextlib.suppress(OSError):
                    process.stdin.write(input_data)
                    process.stdin.close()
                input_data = None
            output_buffer, error_buffer = _stream_output_nonblocking(process, timeout=effective_timeout)

        comm_timeout = None
        if deadline is not None:
            comm_timeout = max(0.01, deadline - time.monotonic())

        output, error = process.communicate(input=input_data, timeout=comm_timeout)
    except subprocess.TimeoutExpired:
        _kill_process(process)
        timeout_msg = _('"%s" command expired timeout') % cmd
        final_err = f'{error_buffer}\n{timeout_msg}' if error_buffer else timeout_msg
        return 1, output_buffer, final_err

    tail_out = _bytes_to_str(output)
    tail_err = _bytes_to_str(error)
    if not interactive and verbose and tail_out:
        _emit_output_chunk(tail_out)

    if not interactive:
        output = f'{output_buffer}{tail_out}' if output_buffer else tail_out
        error = f'{error_buffer}{tail_err}' if error_buffer else tail_err
    else:
        output = tail_out
        error = tail_err

    return process.returncode, output, error


def _kill_process(process):
    """Kill a process tree in a platform-specific way and reap it."""
    if is_linux():
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            with contextlib.suppress(ProcessLookupError, OSError):
                process.kill()
    else:
        try:
            import psutil

            parent = psutil.Process(process.pid)
            for child in parent.children(recursive=True):
                with contextlib.suppress(psutil.NoSuchProcess, psutil.AccessDenied):
                    child.kill()
            with contextlib.suppress(psutil.NoSuchProcess, psutil.AccessDenied):
                parent.kill()
        except Exception:
            with contextlib.suppress(OSError):
                process.kill()

    with contextlib.suppress(Exception):
        process.communicate(timeout=5)


def timeout_execute(cmd, timeout=60, **kwargs):
    """Execute a command with a timeout.

    Args:
        cmd: Command string or list to execute. Using a list forces shell=False for safety.
        timeout: Maximum execution time in seconds (0 for no timeout)

    Returns:
        Tuple of (returncode, stdout, stderr)
    """
    if is_linux() and 'start_new_session' not in kwargs:
        kwargs['start_new_session'] = True

    process = _create_subprocess(cmd, capture_output=True, **kwargs)

    try:
        output, error = process.communicate(timeout=timeout if timeout > 0 else None)
    except subprocess.TimeoutExpired:
        _kill_process(process)
        return 1, '', _('"%s" command expired timeout') % cmd

    return process.returncode, _bytes_to_str(output), _bytes_to_str(error)


def demote(user_uid, user_gid):
    def result():
        if hasattr(os, 'initgroups'):
            initialized = False
            with contextlib.suppress(ImportError, KeyError, OSError):
                import pwd

                username = pwd.getpwuid(user_uid).pw_name
                os.initgroups(username, user_gid)
                initialized = True
            if not initialized and hasattr(os, 'setgroups'):
                os.setgroups([])
        elif hasattr(os, 'setgroups'):
            os.setgroups([])

        os.setgid(user_gid)
        os.setuid(user_uid)

    return result
