import os
import shutil
import subprocess
import sys

# Windows HKLM App Paths key location
APP_PATHS_BASE = r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths'
EXE_NAME = 'migasfree.exe'
SHIM_NAME = 'migasfree.cmd'


def register_in_app_paths(exe_path: str, install_dir: str) -> bool:
    """Registers the executable in Windows App Paths for global shell execution.

    Args:
        exe_path: The absolute path to the executable file.
        install_dir: The directory containing the executable.

    Returns:
        True if the registration succeeded, False otherwise.
    """
    if sys.platform != 'win32':
        return True

    import winreg

    app_paths_key = f'{APP_PATHS_BASE}\\{EXE_NAME}'
    try:
        # HKLM App Paths enables global execution without polluting %PATH%
        with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, app_paths_key) as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, exe_path)
            winreg.SetValueEx(key, 'Path', 0, winreg.REG_SZ, install_dir)
        print(f"Successfully registered '{EXE_NAME}' in Windows App Paths.")
    except PermissionError:
        print(
            f"Permission denied: Unable to register '{EXE_NAME}' in App Paths. Run as Administrator.",
            file=sys.stderr,
        )
        return False
    except Exception as e:
        print(f'Error writing Registry App Paths: {e}', file=sys.stderr)
        return False

    return True


def _trusted_system_roots():
    roots = []
    for env_key in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'SYSTEMROOT', 'WINDIR'):
        val = os.environ.get(env_key)
        if val:
            roots.append(os.path.abspath(val))
    return roots


def _is_under_trusted_root(candidate_dir: str) -> bool:
    abs_candidate = os.path.abspath(candidate_dir)
    for root in _trusted_system_roots():
        try:
            if os.path.commonpath([os.path.normcase(root), os.path.normcase(abs_candidate)]) == os.path.normcase(root):
                return True
        except ValueError:
            continue
    return False


def get_wpt_bin_dir() -> str:
    """Finds the trusted directory where wpt is installed."""
    program_files = os.environ.get('PROGRAMFILES', 'C:\\Program Files')
    wpt_default = os.path.join(program_files, 'wpt')
    if os.path.isfile(os.path.join(wpt_default, 'wpt.exe')) or os.path.isdir(wpt_default):
        return wpt_default

    path_dirs = os.environ.get('PATH', '').split(os.pathsep)
    for d in path_dirs:
        if d and _is_under_trusted_root(d) and os.path.isfile(os.path.join(d, 'wpt.exe')):
            return d

    return ''


def _apply_windows_dir_acl(path: str, allow_users_read: bool = False) -> bool:
    """Lock down directory DACL to SYSTEM and Administrators (optionally Users RX)."""
    if sys.platform != 'win32':
        return True

    try:
        import ntsecuritycon
        import win32security

        system_sid = win32security.CreateWellKnownSid(win32security.WinLocalSystemSid, None)
        admins_sid = win32security.CreateWellKnownSid(win32security.WinBuiltinAdministratorsSid, None)
        inherit_flags = ntsecuritycon.OBJECT_INHERIT_ACE | ntsecuritycon.CONTAINER_INHERIT_ACE

        dacl = win32security.ACL()
        dacl.AddAccessAllowedAceEx(win32security.ACL_REVISION, inherit_flags, ntsecuritycon.GENERIC_ALL, system_sid)
        dacl.AddAccessAllowedAceEx(win32security.ACL_REVISION, inherit_flags, ntsecuritycon.GENERIC_ALL, admins_sid)
        if allow_users_read:
            users_sid = win32security.CreateWellKnownSid(win32security.WinBuiltinUsersSid, None)
            dacl.AddAccessAllowedAceEx(
                win32security.ACL_REVISION,
                inherit_flags,
                ntsecuritycon.GENERIC_READ | ntsecuritycon.GENERIC_EXECUTE,
                users_sid,
            )

        win32security.SetNamedSecurityInfo(
            path,
            win32security.SE_FILE_OBJECT,
            win32security.DACL_SECURITY_INFORMATION | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
            None,
            None,
            dacl,
            None,
        )
        return True
    except ImportError:
        system_root = os.environ.get('SYSTEMROOT', 'C:\\Windows')
        icacls = os.path.join(system_root, 'System32', 'icacls.exe')
        cmd = [
            icacls,
            path,
            '/inheritance:r',
            '/grant:r',
            '*S-1-5-18:(OI)(CI)F',
            '*S-1-5-32-544:(OI)(CI)F',
        ]
        if allow_users_read:
            cmd.append('*S-1-5-32-545:(OI)(CI)RX')
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
        return res.returncode == 0
    except Exception as e:
        print(f'Warning: Failed to apply ACL on {path}: {e}', file=sys.stderr)
        return False


def initialize_program_data() -> bool:
    """Pre-create ProgramData directories with restricted DACLs to prevent user hijacking."""
    program_data = os.environ.get('PROGRAMDATA', 'C:\\ProgramData')
    app_data_dir = os.path.join(program_data, 'migasfree-client')
    os.makedirs(app_data_dir, exist_ok=True)
    if not _apply_windows_dir_acl(app_data_dir, allow_users_read=True):
        return False

    for subdir in ('keys', 'mtls', 'devices', 'pre-sync.d', 'post-sync.d', 'events.d', 'tmp'):
        sub_path = os.path.join(app_data_dir, subdir)
        os.makedirs(sub_path, exist_ok=True)
        if not _apply_windows_dir_acl(sub_path, allow_users_read=False):
            return False

    return True


def create_shim(exe_path: str) -> bool:
    """Creates a .cmd shim in the wpt bin directory if possible."""
    wpt_dir = get_wpt_bin_dir()
    if not wpt_dir:
        print('Warning: Could not locate wpt installation directory. Shim was not created.')
        return True

    shim_path = os.path.join(wpt_dir, SHIM_NAME)
    try:
        shim_content = f'@echo off\n"{exe_path}" %*\n'
        with open(shim_path, 'w', encoding='utf-8') as f:
            f.write(shim_content)
        print(f"Successfully created shim '{SHIM_NAME}' at {shim_path}.")
        return True
    except Exception as e:
        print(f'Warning: Failed to create shim at {shim_path}: {e}', file=sys.stderr)
        return False


def update_pkg_list(target_dir: str) -> None:
    """Regenerate the WPT .list manifest with actual installed paths."""
    pkg_list = os.environ.get('WPT_PKG_LIST')
    if not pkg_list:
        return

    files = []
    for root, _, archives in os.walk(target_dir):
        for item in archives:
            files.append(os.path.join(root, item))

    with open(pkg_list, 'w', encoding='utf-8') as f:
        for path in sorted(files):
            f.write(f'{path}\n')


def main():
    # 1. Paths resolution
    wpt_install_dir = os.environ.get('WPT_INSTALL_DIR')
    if not wpt_install_dir:
        print('Error: WPT_INSTALL_DIR is not set.', file=sys.stderr)
        sys.exit(1)

    program_files = os.environ.get('PROGRAMFILES', 'C:\\Program Files')
    target_install_dir = os.path.join(program_files, 'migasfree-client')
    target_exe_path = os.path.join(target_install_dir, EXE_NAME)

    print(f"[*] Relocating migasfree-client files to '{target_install_dir}'...")

    try:
        # Create target directory if it doesn't exist
        if os.path.exists(target_install_dir):
            shutil.rmtree(target_install_dir)

        # Copy from wpt_install_dir to target_install_dir
        shutil.copytree(wpt_install_dir, target_install_dir)

        # Clean up wpt_install_dir to keep it empty and avoid duplication
        for item in os.listdir(wpt_install_dir):
            item_path = os.path.join(wpt_install_dir, item)
            if os.path.isfile(item_path):
                os.remove(item_path)
            elif os.path.isdir(item_path):
                shutil.rmtree(item_path)

        print('[+] Files successfully relocated and managed cache cleared.')
    except Exception as e:
        print(f'Error relocating files: {e}', file=sys.stderr)
        sys.exit(1)

    # Update the WPT .list manifest with the actual installed paths
    update_pkg_list(target_install_dir)

    # 2. Initialize and harden ProgramData directories
    if not initialize_program_data():
        print('Error: Failed to initialize secure ProgramData directories.', file=sys.stderr)
        sys.exit(1)

    # 3. Register in App Paths
    success = register_in_app_paths(target_exe_path, target_install_dir)
    if not success:
        sys.exit(1)

    # 4. Create CLI shim
    create_shim(target_exe_path)

    print('migasfree-client installation completed successfully.')
    sys.exit(0)


if __name__ == '__main__':
    main()
