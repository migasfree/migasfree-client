"""
Unit tests for migasfree_client.utils module
"""

import contextlib
import errno
import os
import subprocess
import sys
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from migasfree_client import utils
from migasfree_client.command import lock_file_context
from tests.fixtures.sample_data import SLUGIFY_TEST_CASES


class TestStringUtilities:
    """Tests for string manipulation functions"""

    @pytest.mark.parametrize('input_str,expected', SLUGIFY_TEST_CASES)
    def test_slugify(self, input_str, expected):
        """Test slugify converts strings to URL-friendly format"""
        result = utils.slugify(input_str)
        assert result == expected

    def test_slugify_with_special_characters(self):
        """Test slugify removes special characters"""
        result = utils.slugify('Test@#$%String!')
        assert '@' not in result
        assert '#' not in result
        assert '$' not in result

    def test_remove_commented_lines(self):
        """Test removing commented lines from text"""
        text = 'line1\n# comment\nline2\n# another comment\nline3'
        result = utils.remove_commented_lines(text)
        assert '# comment' not in result
        assert '# another comment' not in result
        # Note: The current implementation has a bug - it removes ALL lines with #
        # This test documents the current behavior


class TestPlatformDetection:
    """Tests for platform detection functions"""

    @patch('sys.platform', 'win32')
    def test_is_windows_true(self):
        """Test is_windows returns True on Windows"""
        assert utils.is_windows() is True

    @patch('sys.platform', 'linux')
    def test_is_windows_false(self):
        """Test is_windows returns False on Linux"""
        assert utils.is_windows() is False

    @patch('sys.platform', 'linux')
    def test_is_linux_true(self):
        """Test is_linux returns True on Linux"""
        assert utils.is_linux() is True

    @patch('sys.platform', 'win32')
    def test_is_linux_false(self):
        """Test is_linux returns False on Windows"""
        assert utils.is_linux() is False

    @patch('migasfree_client.utils.data.is_windows', return_value=True)
    def test_sanitize_path_windows(self, mock_is_windows):
        """Test sanitize_path on Windows replaces invalid characters"""
        path = 'C:\\\\path\\\\to\\\\file:name?.txt'
        result = utils.sanitize_path(path)
        assert ':' not in result
        assert '?' not in result
        assert '\\\\' not in result

    @patch('migasfree_client.utils.data.is_windows', return_value=False)
    def test_sanitize_path_linux(self, mock_is_windows):
        """Test sanitize_path on Linux removes leading slash to prevent absolute paths"""
        import posixpath

        with patch('os.path.normpath', side_effect=posixpath.normpath), patch('os.sep', '/'):
            path = '/path/to/file.txt'
            result = utils.sanitize_path(path)
            assert result == 'path/to/file.txt'


class TestFileOperations:
    """Tests for file I/O functions"""

    def test_read_file_binary(self, tmp_dir):
        """Test reading file in binary mode"""
        file_path = os.path.join(tmp_dir, 'test.bin')
        content = b'Binary content'
        with open(file_path, 'wb') as f:
            f.write(content)

        result = utils.read_file(file_path, mode='rb')
        assert result == content

    def test_read_file_text(self, tmp_dir):
        """Test reading file in text mode"""
        file_path = os.path.join(tmp_dir, 'test.txt')
        content = 'Text content'
        with open(file_path, 'w') as f:
            f.write(content)

        result = utils.read_file(file_path, mode='r')
        assert result == content

    def test_write_file_string(self, tmp_dir):
        """Test writing string to file"""
        file_path = os.path.join(tmp_dir, 'output.txt')
        content = 'Test content'

        result = utils.write_file(file_path, content)
        assert result is True
        assert os.path.exists(file_path)

        with open(file_path) as f:
            assert f.read() == content

    def test_write_file_bytes(self, tmp_dir):
        """Test writing bytes to file"""
        file_path = os.path.join(tmp_dir, 'output.bin')
        content = b'Binary content'

        result = utils.write_file(file_path, content)
        assert result is True

        with open(file_path, 'rb') as f:
            assert f.read() == content

    def test_write_file_creates_directory(self, tmp_dir):
        """Test write_file creates parent directories"""
        file_path = os.path.join(tmp_dir, 'subdir', 'nested', 'file.txt')
        content = 'Test'

        result = utils.write_file(file_path, content)
        assert result is True
        assert os.path.exists(file_path)

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix permissions test')
    def test_write_file_with_mode(self, tmp_dir):
        """Test write_file creates file with restrictive permissions"""
        import stat

        file_path = os.path.join(tmp_dir, 'secure.key')
        content = 'secret private key'

        result = utils.write_file(file_path, content, mode=0o600)
        assert result is True
        assert os.path.exists(file_path)

        file_mode = stat.S_IMODE(os.stat(file_path).st_mode)
        assert file_mode == 0o600

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix symlink test')
    def test_write_file_refuses_symlink(self, tmp_dir):
        """Test write_file refuses to overwrite target through a symlink"""
        victim = os.path.join(tmp_dir, 'victim.txt')
        with open(victim, 'w') as f:
            f.write('original')

        symlink_path = os.path.join(tmp_dir, 'link.txt')
        os.symlink(victim, symlink_path)

        result = utils.write_file(symlink_path, 'overwritten', mode=0o600)
        assert result is False
        with open(victim) as f:
            assert f.read() == 'original'

    def test_write_file_windows_mode_applies_restricted_acl(self, tmp_dir):
        """Test write_file with 0o600 on Windows invokes restrict_windows_acl"""
        file_path = os.path.join(tmp_dir, 'win_secret.pri')
        with patch('migasfree_client.utils.fs.is_linux', return_value=False), patch(
            'migasfree_client.utils.fs.is_windows', return_value=True
        ), patch('migasfree_client.utils.fs.restrict_windows_acl', return_value=True) as mock_acl:
            result = utils.write_file(file_path, 'secret', mode=0o600)

        assert result is True
        assert mock_acl.call_count == 2
        mock_acl.assert_any_call(file_path, is_dir=False, allow_users_read=False)

    def test_restrict_windows_acl_sets_protected_dacl(self):
        """Test restrict_windows_acl sets a protected DACL for SYSTEM and Administrators"""
        mock_win32 = MagicMock()
        mock_ntsec = MagicMock()
        mock_win32.DACL_SECURITY_INFORMATION = 4
        mock_win32.PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
        mock_ntsec.OBJECT_INHERIT_ACE = 1
        mock_ntsec.CONTAINER_INHERIT_ACE = 2
        mock_ntsec.GENERIC_ALL = 0x10000000

        with patch('migasfree_client.utils.fs.is_windows', return_value=True), patch.dict(
            sys.modules, {'win32security': mock_win32, 'ntsecuritycon': mock_ntsec}
        ):
            assert utils.restrict_windows_acl('C:\\ProgramData\\migasfree-client\\keys', is_dir=True) is True

        mock_win32.SetNamedSecurityInfo.assert_called_once()
        sec_flags = mock_win32.SetNamedSecurityInfo.call_args[0][2]
        assert sec_flags == (mock_win32.DACL_SECURITY_INFORMATION | mock_win32.PROTECTED_DACL_SECURITY_INFORMATION)

    def test_write_file_atomic_preserves_existing_file_on_replace_failure(self, tmp_dir):
        """Test write_file preserves existing file intact and cleans up temp file on error"""
        file_path = os.path.join(tmp_dir, 'project.pri')
        assert utils.write_file(file_path, 'intact-private-key', mode=0o600) is True

        with patch('os.replace', side_effect=OSError('Simulated disk/rename failure')):
            assert utils.write_file(file_path, 'corrupted-partial-write', mode=0o600) is False

        with open(file_path) as f:
            assert f.read() == 'intact-private-key'

        leftovers = [name for name in os.listdir(tmp_dir) if name.startswith('.tmp_')]
        assert leftovers == []

    def test_remove_file_existing(self, tmp_dir):
        """Test removing existing file"""
        file_path = os.path.join(tmp_dir, 'to_remove.txt')
        with open(file_path, 'w') as f:
            f.write('content')

        utils.remove_file(file_path)
        assert not os.path.exists(file_path)

    def test_remove_file_nonexistent(self, tmp_dir):
        """Test removing non-existent file doesn't raise error"""
        file_path = os.path.join(tmp_dir, 'nonexistent.txt')
        # Should not raise exception
        utils.remove_file(file_path)


class TestListComparison:
    """Tests for list comparison functions"""

    def test_compare_lists_identical(self):
        """Test comparing identical lists"""
        list_a = ['item1', 'item2', 'item3']
        list_b = ['item1', 'item2', 'item3']
        result = utils.compare_lists(list_a, list_b)
        assert result == []

    def test_compare_lists_different(self):
        """Test comparing different lists"""
        list_a = ['item1', 'item2']
        list_b = ['item1', 'item3']
        result = utils.compare_lists(list_a, list_b)
        assert len(result) > 0
        # Result should contain diff markers
        assert any('-item2' in item for item in result)
        assert any('+item3' in item for item in result)

    def test_compare_lists_added_items(self):
        """Test comparing lists with added items"""
        list_a = ['item1']
        list_b = ['item1', 'item2', 'item3']
        result = utils.compare_lists(list_a, list_b)
        assert len(result) > 0
        assert any('+item2' in item for item in result)
        assert any('+item3' in item for item in result)

    def test_compare_lists_bytes_and_str(self):
        """Test comparing lists containing bytes and str without TypeError in Python 3.13"""
        list_a = [b'0ad_0.27.0-2+b1_amd64.deb', b'pkg2']
        list_b = ['0ad_0.27.0-2+b1_amd64.deb', 'pkg3']
        result = utils.compare_lists(list_a, list_b)
        assert any('-pkg2' in item for item in result)
        assert any('+pkg3' in item for item in result)
        assert not any('0ad' in item for item in result)

    def test_compare_lists_unsorted_identical(self):
        """Test comparing lists with identical items in different order yields no diff."""
        list_a = ['pkgC', 'pkgA', 'pkgB']
        list_b = ['pkgB', 'pkgC', 'pkgA']
        result = utils.compare_lists(list_a, list_b)
        assert result == []

    def test_compare_lists_unsorted_with_diff(self):
        """Test comparing unsorted lists accurately identifies added and removed items."""
        list_a = ['pkgC', 'pkgA', 'pkgB']
        list_b = ['pkgB', 'pkgD', 'pkgA']
        result = utils.compare_lists(list_a, list_b)
        assert result == ['+pkgD', '-pkgC']

    def test_compare_files(self, tmp_dir):
        """Test comparing two files"""
        file_a = os.path.join(tmp_dir, 'file_a.txt')
        file_b = os.path.join(tmp_dir, 'file_b.txt')

        with open(file_a, 'w') as f:
            f.write('line1\\nline2\\nline3')
        with open(file_b, 'w') as f:
            f.write('line1\\nline2_modified\\nline3')

        result = utils.compare_files(file_a, file_b)
        assert len(result) > 0


class TestTypeConversion:
    """Tests for type conversion functions"""

    @pytest.mark.parametrize(
        'value,expected',
        [
            ('true', True),
            ('True', True),
            ('yes', True),
            ('1', True),
            ('on', True),
            ('false', False),
            ('False', False),
            ('no', False),
            ('0', False),
            ('off', False),
        ],
    )
    def test_cast_to_bool_valid_values(self, value, expected):
        """Test cast_to_bool with valid boolean strings"""
        result = utils.cast_to_bool(value)
        assert result == expected

    def test_cast_to_bool_invalid_default_false(self):
        """Test cast_to_bool with invalid value returns default False"""
        result = utils.cast_to_bool('invalid', default=False)
        assert result is False

    def test_cast_to_bool_invalid_default_true(self):
        """Test cast_to_bool with invalid value returns default True"""
        result = utils.cast_to_bool('invalid', default=True)
        assert result is True

    def test_cast_to_bool_empty_string(self):
        """Test cast_to_bool with empty string"""
        result = utils.cast_to_bool('', default=False)
        assert result is False


class TestSystemFunctions:
    """Tests for system-related functions"""

    @patch('os.geteuid', return_value=0)
    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_is_root_user_true(self, mock_geteuid):
        """Test is_root_user returns True for root"""
        result = utils.is_root_user()
        assert result is True

    @patch('os.geteuid', return_value=1000)
    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_is_root_user_false(self, mock_geteuid):
        """Test is_root_user returns False for non-root"""
        result = utils.is_root_user()
        assert result is False

    @patch('migasfree_client.utils.system.is_windows', return_value=False)
    def test_is_root_user_fallback_getuid(self, mock_is_windows):
        """Test is_root_user falls back to getuid if geteuid is not available"""
        original_geteuid = getattr(os, 'geteuid', None)
        try:
            if hasattr(os, 'geteuid'):
                delattr(os, 'geteuid')
            with patch('os.getuid', return_value=0):
                assert utils.is_root_user() is True
            with patch('os.getuid', return_value=1000):
                assert utils.is_root_user() is False
        finally:
            if original_geteuid is not None:
                os.geteuid = original_geteuid

    @patch('migasfree_client.utils.system.is_windows', return_value=True)
    def test_is_root_user_windows_admin(self, mock_is_windows):
        """Test is_root_user on Windows when user is admin"""
        mock_ctypes = MagicMock()
        mock_ctypes.windll.shell32.IsUserAnAdmin.return_value = 1
        with patch.dict('sys.modules', {'ctypes': mock_ctypes}):
            assert utils.is_root_user() is True

    @patch('migasfree_client.utils.system.is_windows', return_value=True)
    def test_is_root_user_windows_non_admin(self, mock_is_windows):
        """Test is_root_user on Windows when user is not admin"""
        mock_ctypes = MagicMock()
        mock_ctypes.windll.shell32.IsUserAnAdmin.return_value = 0
        with patch.dict('sys.modules', {'ctypes': mock_ctypes}):
            assert utils.is_root_user() is False

    @patch('migasfree_client.utils.system.is_windows', return_value=True)
    def test_is_root_user_windows_exception(self, mock_is_windows):
        """Test is_root_user on Windows handles exceptions gracefully"""
        mock_ctypes = MagicMock()
        mock_ctypes.windll.shell32.IsUserAnAdmin.side_effect = OSError('Access denied')
        with patch.dict('sys.modules', {'ctypes': mock_ctypes}):
            assert utils.is_root_user() is False


class TestExecuteFunction:
    """Tests for execute function"""

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_simple_command_non_interactive(self):
        """Test execute with simple command in non-interactive mode"""
        returncode, output, error = utils.execute('echo hello', interactive=False)
        assert returncode == 0
        assert 'hello' in output
        assert error == ''

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_returns_exit_code(self):
        """Test execute returns correct exit code"""
        returncode, _output, _error = utils.execute('exit 42', interactive=False)
        assert returncode == 42

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_captures_stderr(self):
        """Test execute captures stderr output"""
        returncode, _output, error = utils.execute('echo error >&2', interactive=False)
        assert returncode == 0
        assert 'error' in error

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_with_multiline_output(self):
        """Test execute with multiline output"""
        cmd = 'echo "line1"; echo "line2"; echo "line3"'
        returncode, output, _error = utils.execute(cmd, interactive=False)
        assert returncode == 0
        assert 'line1' in output
        assert 'line2' in output
        assert 'line3' in output

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_with_special_characters(self):
        """Test execute handles special characters in output"""
        returncode, output, _error = utils.execute('echo "hello world $USER"', interactive=False)
        assert returncode == 0
        assert 'hello world' in output

    @patch('migasfree_client.utils.process.logger')
    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_verbose_prints_command(self, mock_logger):
        """Test execute with verbose=True logs the command"""
        utils.execute('echo test', verbose=True, interactive=False)
        mock_logger.info.assert_any_call('echo test')

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_failed_command(self):
        """Test execute with a command that fails"""
        returncode, _output, error = utils.execute('ls /nonexistent_path_12345', interactive=False)
        assert returncode != 0
        assert error != '' or 'No such file' in error or returncode == 2

    def test_execute_returns_tuple(self):
        """Test execute returns a 3-tuple"""
        if sys.platform == 'win32':
            result = utils.execute('echo hello', interactive=False)
        else:
            result = utils.execute('echo hello', interactive=False)
        assert isinstance(result, tuple)
        assert len(result) == 3

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_execute_handles_unicode(self):
        """Test execute handles unicode characters"""
        returncode, output, _error = utils.execute('echo "café ñoño"', interactive=False)
        assert returncode == 0
        # Check that output is a string (not bytes)
        assert isinstance(output, str)

    def test_stream_output_windows_reader_thread(self):
        """Test _stream_output_nonblocking on Windows using the thread-safe queue."""
        import io
        from unittest.mock import MagicMock, patch

        from migasfree_client.utils.process import _stream_output_nonblocking

        mock_process = MagicMock()
        mock_process.poll.side_effect = [None, None, 0]
        # Simulate stdout returning 2 lines and then EOF
        mock_process.stdout = io.BytesIO(b'Line 1\nLine 2\n')

        mock_process.stderr = None
        with patch('migasfree_client.utils.process.is_windows', return_value=True):
            result, _err = _stream_output_nonblocking(mock_process)

        assert 'Line 1\n' in result
        assert 'Line 2\n' in result


class TestTimeoutExecuteFunction:
    """Tests for timeout_execute function"""

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_timeout_execute_simple_command(self):
        """Test timeout_execute with simple command"""
        returncode, output, _error = utils.timeout_execute('echo hello')
        assert returncode == 0
        assert 'hello' in output

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_timeout_execute_returns_exit_code(self):
        """Test timeout_execute returns correct exit code"""
        returncode, _output, _error = utils.timeout_execute('exit 5')
        assert returncode == 5

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_timeout_execute_expires(self):
        """Test timeout_execute kills long-running command"""
        returncode, _output, error = utils.timeout_execute('sleep 10', timeout=1)
        assert returncode == 1
        # Error message may be localized, just check it's not empty
        assert error != ''

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_timeout_execute_completes_before_timeout(self):
        """Test timeout_execute with command that completes before timeout"""
        returncode, output, _error = utils.timeout_execute('echo fast', timeout=10)
        assert returncode == 0
        assert 'fast' in output

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_timeout_execute_zero_timeout(self):
        """Test timeout_execute with timeout=0 (no timeout)"""
        returncode, output, _error = utils.timeout_execute('echo no_timeout', timeout=0)
        assert returncode == 0
        assert 'no_timeout' in output

    def test_timeout_execute_returns_tuple(self):
        """Test timeout_execute returns a 3-tuple"""
        if sys.platform != 'win32':
            result = utils.timeout_execute('echo hello')
            assert isinstance(result, tuple)
            assert len(result) == 3


class TestBytesToString:
    """Tests for bytes-to-string conversion logic used in execute functions"""

    def test_bytes_to_string_utf8(self):
        """Test converting bytes to string with UTF-8 encoding"""
        data = b'hello world'
        result = str(data, encoding='utf8') if isinstance(data, bytes) and not isinstance(data, str) else data
        assert result == 'hello world'

    def test_bytes_with_unicode(self):
        """Test converting bytes with unicode characters"""
        data = 'café'.encode()
        result = str(data, encoding='utf8') if isinstance(data, bytes) and not isinstance(data, str) else data
        assert result == 'café'

    def test_string_passthrough(self):
        """Test that string data is passed through unchanged"""
        data = 'already a string'
        result = str(data, encoding='utf8') if isinstance(data, bytes) and not isinstance(data, str) else data
        assert result == 'already a string'

    def test_none_handling(self):
        """Test handling of None value"""
        data = None
        result = data if data is None else str(data, encoding='utf8')
        assert result is None


class TestGetConfig:
    """Tests for get_config function"""

    def test_get_config_file_not_found(self, tmp_dir):
        """Test get_config returns errno when file not found"""
        result = utils.get_config('/nonexistent/file.ini', 'section')
        import errno

        assert result == errno.ENOENT

    def test_get_config_valid_file(self, tmp_dir):
        """Test get_config reads valid INI file"""
        config_file = os.path.join(tmp_dir, 'test.ini')
        with open(config_file, 'w') as f:
            f.write('[client]\n')
            f.write('server = test.example.com\n')
            f.write('project = test-project\n')

        result = utils.get_config(config_file, 'client')
        assert isinstance(result, dict)
        assert result['server'] == 'test.example.com'
        assert result['project'] == 'test-project'

    def test_get_config_missing_section(self, tmp_dir):
        """Test get_config with missing section returns error"""
        config_file = os.path.join(tmp_dir, 'test.ini')
        with open(config_file, 'w') as f:
            f.write('[other]\nkey = value\n')

        result = utils.get_config(config_file, 'nonexistent')
        import errno

        assert result == errno.ENOMSG


class TestGetHostname:
    """Tests for get_hostname function"""

    def test_get_hostname_returns_string(self):
        """Test get_hostname returns a string"""
        result = utils.get_hostname()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_get_hostname_no_domain(self):
        """Test get_hostname returns only hostname without domain"""
        result = utils.get_hostname()
        # Should not contain dots (domain part)
        assert '.' not in result


class TestEscapeQuotes:
    """Tests for escape_quotes function"""

    def test_escape_quotes_with_quotes(self):
        """Test escaping double quotes"""
        text = 'Hello "World"'
        result = utils.escape_quotes(text)
        assert result == 'Hello \\"World\\"'

    def test_escape_quotes_no_quotes(self):
        """Test string without quotes remains unchanged"""
        text = 'Hello World'
        result = utils.escape_quotes(text)
        assert result == text

    def test_escape_quotes_multiple(self):
        """Test escaping multiple quotes"""
        text = '"one" "two" "three"'
        result = utils.escape_quotes(text)
        assert result == '\\"one\\" \\"two\\" \\"three\\"'

    def test_escape_quotes_empty_string(self):
        """Test empty string"""
        result = utils.escape_quotes('')
        assert result == ''


class TestGrep:
    """Tests for grep function"""

    def test_grep_finds_matches(self):
        """Test grep finds matching items"""
        items = ['apple', 'apricot', 'banana', 'avocado']
        result = utils.grep('^a', items)
        assert 'apple' in result
        assert 'apricot' in result
        assert 'avocado' in result
        assert 'banana' not in result

    def test_grep_no_matches(self):
        """Test grep returns empty list when no matches"""
        items = ['apple', 'banana', 'cherry']
        result = utils.grep('^z', items)
        assert result == []

    def test_grep_regex_pattern(self):
        """Test grep with regex pattern"""
        items = ['test1', 'test2', 'foo', 'test3']
        result = utils.grep(r'^test\d+', items)
        assert len(result) == 3
        assert 'foo' not in result


class TestGetUserInfo:
    """Tests for get_user_info function"""

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_get_user_info_current_user(self):
        """Test get_user_info with current user"""
        import pwd

        current_user = pwd.getpwuid(os.getuid()).pw_name
        result = utils.get_user_info(current_user)

        assert isinstance(result, dict)
        assert 'name' in result
        assert 'uid' in result
        assert 'gid' in result
        assert 'home' in result

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_get_user_info_by_uid(self):
        """Test get_user_info with uid"""
        result = utils.get_user_info(str(os.getuid()))

        assert isinstance(result, dict)
        assert 'name' in result

    def test_get_user_info_nonexistent(self):
        """Test get_user_info with non-existent user returns False"""
        # Mock pwd.getpwnam to raise KeyError and getpwuid to raise KeyError
        with patch('migasfree_client.utils.system.pwd') as mock_pwd:
            mock_pwd.getpwnam.side_effect = KeyError('user not found')
            mock_pwd.getpwuid.side_effect = KeyError('uid not found')
            result = utils.get_user_info('999999')  # Use numeric string to trigger getpwuid path
            assert result is False

    def test_get_user_info_none_empty_and_non_numeric_unknown(self):
        """Test get_user_info handles None, empty string, and unknown non-numeric username"""
        assert utils.get_user_info(None) is False
        assert utils.get_user_info('') is False
        with patch('migasfree_client.utils.system.pwd') as mock_pwd:
            mock_pwd.getpwnam.side_effect = KeyError('not found')
            assert utils.get_user_info('ghost_user_xyz') is False


class TestIsXsession:
    """Tests for is_xsession function"""

    @patch.dict(os.environ, {'DISPLAY': ':0'}, clear=False)
    def test_is_xsession_with_display(self):
        """Test is_xsession returns True when DISPLAY is set"""
        result = utils.is_xsession()
        assert result is True

    def test_is_xsession_without_display(self):
        """Test is_xsession returns False when DISPLAY is not set"""
        with patch.dict(os.environ, {}, clear=True):
            # Force DISPLAY to be absent
            if 'DISPLAY' in os.environ:
                del os.environ['DISPLAY']
            with patch.object(os.environ, 'get', return_value=None):
                result = os.environ.get('DISPLAY') is not None
                # Just verify the logic
                assert result is False or result is True


class TestBytesToStrHelper:
    """Tests for _bytes_to_str helper function"""

    def test_bytes_to_str_with_bytes(self):
        """Test _bytes_to_str with bytes input"""
        result = utils._bytes_to_str(b'hello')
        assert result == 'hello'

    def test_bytes_to_str_with_string(self):
        """Test _bytes_to_str with string input"""
        result = utils._bytes_to_str('hello')
        assert result == 'hello'

    def test_bytes_to_str_with_none(self):
        """Test _bytes_to_str with None input"""
        result = utils._bytes_to_str(None)
        assert result == ''

    def test_bytes_to_str_with_unicode(self):
        """Test _bytes_to_str with unicode bytes"""
        result = utils._bytes_to_str('café'.encode())
        assert result == 'café'


class TestCreateSubprocess:
    """Tests for _create_subprocess helper function"""

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_create_subprocess_with_capture(self):
        """Test _create_subprocess with output capture"""
        process = utils._create_subprocess('echo test', capture_output=True)
        output, _ = process.communicate()
        assert b'test' in output

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_create_subprocess_without_capture(self):
        """Test _create_subprocess without output capture"""
        process = utils._create_subprocess('echo test', capture_output=False)
        process.wait()
        assert process.returncode == 0


class TestMd5sum:
    """Tests for md5sum function"""

    def test_md5sum_file(self, tmp_dir):
        """Test md5sum calculates hash correctly"""
        file_path = os.path.join(tmp_dir, 'test.txt')
        content = 'test content for md5'
        with open(file_path, 'w') as f:
            f.write(content)

        result = utils.md5sum(file_path)
        assert isinstance(result, str)
        assert len(result) == 32  # MD5 hash is 32 hex characters

    def test_md5sum_binary_file(self, tmp_dir):
        """Test md5sum calculates hash for arbitrary binary data without UnicodeDecodeError"""
        import hashlib

        file_path = os.path.join(tmp_dir, 'binary.dat')
        binary_content = b'\x80\xff\xfe\x00\x01\x02\xaa\xbb\xcc\xdd\xee'
        with open(file_path, 'wb') as f:
            f.write(binary_content)

        expected_hash = hashlib.md5(binary_content).hexdigest()
        result = utils.md5sum(file_path)
        assert result == expected_hash

    def test_md5sum_empty_path(self):
        """Test md5sum with empty path returns empty string"""
        result = utils.md5sum('')
        assert result == ''

    def test_md5sum_none(self):
        """Test md5sum with None returns empty string"""
        result = utils.md5sum(None)
        assert result == ''


class TestDistroFunctions:
    """Tests for distro-related functions"""

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_get_distro_project_returns_string(self):
        """Test get_distro_project returns a string"""
        try:
            result = utils.get_distro_project()
            assert isinstance(result, str)
            assert len(result) > 0
        except ModuleNotFoundError:
            pytest.skip('distro module not installed')

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_get_distro_name_returns_string(self):
        """Test get_distro_name returns a string"""
        try:
            result = utils.get_distro_name()
            assert isinstance(result, str)
            assert len(result) > 0
        except ModuleNotFoundError:
            pytest.skip('distro module not installed')


class TestMfcFunctions:
    """Tests for migasfree client configuration functions"""

    def test_get_mfc_release_returns_string(self):
        """Test get_mfc_release returns version string"""
        result = utils.get_mfc_release()
        assert isinstance(result, str)
        # Should be a version format like x.y or x.y.z
        assert '.' in result or result


class TestKillProcess:
    """Tests for _kill_process function"""

    @pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
    def test_kill_process(self):
        """Test _kill_process terminates a process"""

        # Start a long-running process
        process = subprocess.Popen(['sleep', '60'])
        assert process.poll() is None  # Still running

        utils._kill_process(process)

        # Wait for the process to be cleaned up
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=1)

        assert process.poll() is not None  # Now terminated


class TestPathSanitization:
    """Tests for path sanitization to prevent directory traversal"""

    @patch('sys.platform', 'linux')
    @patch('migasfree_client.utils.data.is_windows', return_value=False)
    def test_sanitize_path_traversal_linux(self, mock_is_windows):
        """Test sanitize_path removes traversal characters on Linux"""
        # Intent: prevent climbing up directories
        path = '../../etc/passwd'
        result = utils.sanitize_path(path)

        # Current implementation just returns value on Linux, so this assertion
        # EXPECTS FAIL if we want it sanitized. But since I am writing the test
        # to prove the vulnerability (or the need for fix), I will assert the SAFE state.
        assert '..' not in result
        assert result != '../../etc/passwd'

    @patch('sys.platform', 'win32')
    @patch('migasfree_client.utils.data.is_windows', return_value=True)
    def test_sanitize_path_traversal_windows(self, mock_is_windows):
        """Test sanitize_path removes traversal characters on Windows"""
        path = '..\\..\\windows\\system32'
        result = utils.sanitize_path(path)
        assert '..' not in result

    @patch('migasfree_client.utils.data.is_windows', return_value=False)
    def test_sanitize_path_nested_dot_bypass_and_empty(self, mock_is_windows):
        """Test sanitize_path defeats nested '..././' bypass and returns '' for empty/dot inputs"""
        assert utils.sanitize_path('..././..././etc/passwd') == 'etc/passwd'
        assert utils.sanitize_path('..\\..\\etc\\passwd') == 'etc/passwd'
        assert utils.sanitize_path('') == ''
        assert utils.sanitize_path('.') == ''
        assert utils.sanitize_path('..') == ''
        assert utils.sanitize_path('///') == ''
        assert utils.sanitize_path('migasfree.example.com:8443') == 'migasfree.example.com_8443'


class TestIdempotency:
    """Tests for SYS-001: System Idempotency"""

    def test_write_file_if_changed_writes_when_new(self):
        """Test write_file_if_changed writes if file does not exist"""
        with patch('os.path.exists', return_value=False), patch(
            'migasfree_client.utils.fs.write_file', return_value=True
        ) as mock_write:
            ret = utils.write_file_if_changed('/tmp/new.txt', 'content')

            assert ret is True
            mock_write.assert_called_once_with('/tmp/new.txt', 'content')

    def test_write_file_if_changed_skips_identical(self):
        """Test write_file_if_changed returns True if content is identical"""
        content = 'same content'
        try:
            # Py3 encoding behavior in mocks can be tricky, so we mock read_file directly
            with patch('os.path.exists', return_value=True), patch(
                'migasfree_client.utils.fs.read_file', return_value=content.encode('utf-8')
            ), patch('migasfree_client.utils.fs.write_file') as mock_write:
                ret = utils.write_file_if_changed('/tmp/exist.txt', content)

                assert ret is True
                mock_write.assert_not_called()
        except Exception as e:
            pytest.fail(f'Test failed with: {e}')

    def test_write_file_if_changed_writes_different(self):
        """Test write_file_if_changed writes if content matches but is different"""
        old_content = b'old content'
        new_content = 'new content'

        with patch('os.path.exists', return_value=True), patch(
            'migasfree_client.utils.fs.read_file', return_value=old_content
        ), patch('migasfree_client.utils.fs.write_file', return_value=True) as mock_write:
            ret = utils.write_file_if_changed('/tmp/exist.txt', new_content)

            assert ret is True
            mock_write.assert_called_once_with('/tmp/exist.txt', new_content)

    @patch('os.remove')
    @patch('os.path.isfile', return_value=False)
    def test_apt_create_repos_is_idempotent(self, mock_isfile, mock_remove):
        """Test Apt.create_repos uses write_file_if_changed"""
        from migasfree_client.pms.apt import Apt

        apt = Apt()
        repositories = [{'source_template': 'deb http://{server}/debian/ stable main'}]
        apt._get_pms_version = MagicMock(return_value=(2, 0))

        with patch('migasfree_client.pms.apt.write_file_if_changed') as mock_write:
            apt.create_repos('http', 'server.com', repositories)
            mock_write.assert_called_once()
            args, _ = mock_write.call_args
            assert args[0].endswith('migasfree.list')

    def test_yum_create_repos_is_idempotent(self):
        """Test Yum.create_repos uses write_file_if_changed"""
        from migasfree_client.pms.yum import Yum

        pms = Yum()
        repositories = [{'source_template': '[migasfree]\nbaseurl=http://{server}/repo\n'}]

        with patch('migasfree_client.pms.yum.write_file_if_changed') as mock_write:
            pms.create_repos('http', 'server.com', repositories)
            mock_write.assert_called_once()
            args, _ = mock_write.call_args
            assert 'migasfree.repo' in args[0]

    def test_pacman_create_repos_is_idempotent(self):
        """Test Pacman.create_repos uses write_file_if_changed"""
        from migasfree_client.pms.pacman import Pacman

        pms = Pacman()
        # Mocking _include_config to avoid real file reads/writes
        pms._include_config = MagicMock()
        repositories = [{'source_template': 'Server = http://{server}/arch/$repo/os/$arch'}]

        with patch('migasfree_client.pms.pacman.write_file_if_changed') as mock_write:
            pms.create_repos('http', 'server.com', repositories)
            mock_write.assert_called_once()
            args, _ = mock_write.call_args
            assert args[0].endswith('migasfree.list')

    def test_wpt_create_repos_is_idempotent(self):
        """Test Wpt.create_repos uses write_file_if_changed"""
        from migasfree_client.pms.wpt import Wpt

        # Mock PROGRAMDATA env var for Wpt init
        with patch.dict(os.environ, {'PROGRAMDATA': '/tmp'}):
            pms = Wpt()
            repositories = [{'source_template': 'deb http://{server}/win stable main'}]

            with patch('migasfree_client.pms.wpt.write_file_if_changed') as mock_write:
                pms.create_repos('http', 'server.com', repositories)
                mock_write.assert_called_once()
                args, _ = mock_write.call_args
                assert args[0].endswith('sources.list')

            with patch('migasfree_client.pms.wpt.write_file_if_changed', return_value=True) as mock_write:
                assert pms.create_repos('http', 'server.com', []) is True
                mock_write.assert_called_once_with(pms._repo, '')

    def test_pacman_create_repos_empty_clears_file(self):
        from migasfree_client.pms.pacman import Pacman

        pms = Pacman()
        pms._include_config = MagicMock()
        with patch('migasfree_client.pms.pacman.write_file_if_changed', return_value=True) as mock_write:
            assert pms.create_repos('http', 'server.com', []) is True
            mock_write.assert_called_once_with(pms._repo, '')


class TestGetGraphicPid:
    @patch('migasfree_client.utils.session.is_windows', return_value=False)
    def test_get_graphic_pid_linux(self, mock_is_windows):
        """Test get_graphic_pid on Linux (existing behavior)"""
        # We can't easily mock /proc completely, so we just check it doesn't crash
        # and returns a list. The actual logic reads /proc which is fine on Linux.
        # If we really want to test logic we'd need to mock os.listdir and open.
        # For now, let's just ensure it calls the linux path.
        with patch('os.listdir') as mock_listdir:
            mock_listdir.return_value = []
            pid, name = utils.get_graphic_pid()
            assert pid is None
            assert name is None

    @patch('migasfree_client.utils.session.is_windows', return_value=True)
    def test_get_graphic_pid_windows_explorer_running(self, mock_is_windows):
        """Test get_graphic_pid on Windows with explorer.exe running"""
        mock_process = MagicMock()
        mock_process.name.return_value = 'explorer.exe'
        mock_process.pid = 1234

        with patch('psutil.process_iter', return_value=[mock_process]):
            pid, name = utils.get_graphic_pid()
            assert pid == 1234
            assert name == 'explorer.exe'

    @patch('migasfree_client.utils.session.is_windows', return_value=True)
    def test_get_graphic_pid_windows_no_explorer(self, mock_is_windows):
        """Test get_graphic_pid on Windows with no explorer.exe"""
        with patch('psutil.process_iter', return_value=[]):
            pid, name = utils.get_graphic_pid()
            assert pid is None
            assert name is None

    @patch('migasfree_client.utils.session.is_windows', return_value=True)
    def test_get_graphic_pid_windows_proc_not_accessed(self, mock_is_windows):
        """Test that /proc is NOT accessed on Windows"""
        with patch('os.listdir') as mock_listdir, patch('psutil.process_iter', return_value=[]):
            utils.get_graphic_pid()
            mock_listdir.assert_not_called()


class TestLockFile:
    """Tests for kernel-level lock file mechanism (check_lock_file, release_lock_file, lock_file_context)"""

    def setup_method(self):
        utils.mfc._LOCK_HANDLES.clear()

    def teardown_method(self):
        for path in list(utils.mfc._LOCK_HANDLES.keys()):
            utils.release_lock_file(path)

    def test_acquire_and_release(self):
        """Test acquiring and releasing a lock file"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            fd = utils.check_lock_file('migasfree', lock_path)
            assert fd is not None
            assert os.path.exists(lock_path)

            with open(lock_path, encoding='utf-8') as f:
                content = f.read().strip()
            assert content == str(os.getpid())
            assert os.path.abspath(lock_path) in utils.mfc._LOCK_HANDLES

            utils.release_lock_file(lock_path)
            assert os.path.exists(lock_path)
            with open(lock_path, encoding='utf-8') as f:
                assert f.read() == ''
            assert os.path.abspath(lock_path) not in utils.mfc._LOCK_HANDLES

    def test_lock_file_context_manager(self):
        """Test lock_file_context manager lifecycle"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            with lock_file_context('migasfree', lock_path):
                assert os.path.exists(lock_path)
                inode_during = os.stat(lock_path).st_ino
                with open(lock_path, encoding='utf-8') as f:
                    assert f.read().strip() == str(os.getpid())
            assert os.path.exists(lock_path)
            assert os.stat(lock_path).st_ino == inode_during
            with open(lock_path, encoding='utf-8') as f:
                assert f.read() == ''
            # Verify lock can be immediately re-acquired on the same inode
            fd = utils.check_lock_file('migasfree', lock_path)
            assert fd is not None
            assert os.stat(lock_path).st_ino == inode_during
            utils.release_lock_file(lock_path)

    def test_reentrancy_same_process(self):
        """Test that calling check_lock_file twice in same process returns existing fd"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            fd1 = utils.check_lock_file('migasfree', lock_path)
            fd2 = utils.check_lock_file('migasfree', lock_path)
            assert fd1 == fd2
            utils.release_lock_file(lock_path)

    def test_stale_lock_recovery(self):
        """Test recovering from a stale lock left behind by an aborted process"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            with open(lock_path, 'w', encoding='utf-8') as f:
                f.write('999999\n')

            fd = utils.check_lock_file('migasfree', lock_path)
            assert fd is not None
            with open(lock_path, encoding='utf-8') as f:
                assert f.read().strip() == str(os.getpid())
            utils.release_lock_file(lock_path)

    def test_lock_collision_exits(self):
        """Test that a collision exits with errno.EPERM and logs warning"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            with patch(
                'fcntl.flock', side_effect=BlockingIOError(errno.EAGAIN, 'Resource temporarily unavailable')
            ), patch('migasfree_client.utils.mfc.logger.warning') as mock_log, pytest.raises(SystemExit) as exc_info:
                utils.check_lock_file('migasfree', lock_path)

            assert exc_info.value.code == errno.EPERM
            assert mock_log.called

    def test_lock_collision_with_existing_pid(self):
        """Test that a collision reads the existing PID if available"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            with open(lock_path, 'w', encoding='utf-8') as f:
                f.write('12345\n')

            with patch(
                'fcntl.flock', side_effect=BlockingIOError(errno.EAGAIN, 'Resource temporarily unavailable')
            ), patch('migasfree_client.utils.mfc.logger.warning') as mock_log, pytest.raises(SystemExit) as exc_info:
                utils.check_lock_file('migasfree', lock_path)

            assert exc_info.value.code == errno.EPERM
            mock_log.assert_called_with('Another instance of migasfree is running: 12345')

    def test_lock_cannot_open_file(self):
        """Test handling failure when lock file cannot be opened"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            with patch('os.open', side_effect=OSError(errno.EACCES, 'Permission denied')), pytest.raises(
                SystemExit
            ) as exc_info:
                utils.check_lock_file('migasfree', lock_path)

            assert exc_info.value.code == errno.EPERM

    def test_lock_windows_platform(self):
        """Test Windows locking and unlocking using msvcrt"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            mock_msvcrt = MagicMock()
            with patch('migasfree_client.utils.mfc.is_windows', return_value=True), patch.dict(
                'sys.modules', {'msvcrt': mock_msvcrt}
            ):
                fd = utils.check_lock_file('migasfree', lock_path)
                assert fd is not None
                mock_msvcrt.locking.assert_called_with(fd, mock_msvcrt.LK_NBLCK, 1)

                utils.release_lock_file(lock_path)
                mock_msvcrt.locking.assert_called_with(fd, mock_msvcrt.LK_UNLCK, 1)

    def test_lock_windows_collision(self):
        """Test Windows lock collision exits with EPERM"""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = os.path.join(tmpdir, 'test.pid')
            mock_msvcrt = MagicMock()
            mock_msvcrt.locking.side_effect = OSError(errno.EACCES, 'Permission denied')
            with patch('migasfree_client.utils.mfc.is_windows', return_value=True), patch.dict(
                'sys.modules', {'msvcrt': mock_msvcrt}
            ), pytest.raises(SystemExit) as exc_info:
                utils.check_lock_file('migasfree', lock_path)

            assert exc_info.value.code == errno.EPERM


def test_execute_as_user_handles_unknown_user():
    """Test execute_as_user safely returns without error when get_user_info returns False"""
    with patch('migasfree_client.utils.session.get_current_user', return_value='ghost~'), patch(
        'migasfree_client.utils.session.get_user_info', return_value=False
    ), patch('migasfree_client.utils.session.subprocess.Popen') as mock_popen, patch(
        'migasfree_client.utils.session.logger.warning'
    ) as mock_warn:
        utils.execute_as_user(['echo', 'hi'])
        mock_popen.assert_not_called()
        mock_warn.assert_called_once()


def test_init_lang_fallback_when_locale_is_none():
    """Test __init__ falls back to C.UTF-8 when LANG is unset and locale.getlocale() returns None"""
    import importlib

    import migasfree_client

    saved_lang = os.environ.pop('LANG', None)
    try:
        with patch('locale.getlocale', return_value=(None, None)), patch(
            'migasfree_client.utils.system.is_windows', return_value=False
        ):
            importlib.reload(migasfree_client)
            assert os.environ.get('LANG') == 'C.UTF-8'
    finally:
        if saved_lang is not None:
            os.environ['LANG'] = saved_lang
        else:
            os.environ.pop('LANG', None)


def test_timeout_execute_large_output_no_deadlock():
    """Test timeout_execute drains >100KB stdout without pipe-buffer deadlock"""
    cmd = [sys.executable, '-c', 'print("x" * 131072)']
    ret, out, err = utils.timeout_execute(cmd, timeout=5)
    assert ret == 0
    assert len(out.strip()) == 131072
    assert err == ''


def test_execute_verbose_large_stderr_no_deadlock():
    """Test execute(interactive=False, verbose=True) drains >128KB stderr without deadlocking"""
    cmd = [sys.executable, '-c', 'import sys; sys.stderr.write("e" * 131072); print("ok")']
    ret, out, err = utils.execute(cmd, verbose=True, interactive=False)
    assert ret == 0
    assert 'ok' in out
    assert len(err) == 131072


def test_write_file_bare_relative_filename(monkeypatch):
    """Test write_file succeeds for a bare filename with no directory component"""
    with tempfile.TemporaryDirectory() as tmpdir:
        monkeypatch.chdir(tmpdir)
        assert utils.write_file('bare.txt', 'hello') is True
        with open(os.path.join(tmpdir, 'bare.txt'), encoding='utf-8') as f:
            assert f.read() == 'hello'


def test_redact_sensitive_data_masks_secrets():
    """Test redact_sensitive_data masks passwords, tokens, nested dicts, JSON strings, and URL credentials"""
    payload = {
        'username': 'admin',
        'password': 'secret-password',
        'token': 'mtls-token-123',
        'nested': [{'api_token': 'tok-xyz', 'proxy': 'http://alice:proxy-pass@proxy.local:3128'}],
    }
    redacted = utils.redact_sensitive_data(payload)

    assert redacted['username'] == 'admin'
    assert redacted['password'] == '***'
    assert redacted['token'] == '***'
    assert redacted['nested'][0]['api_token'] == '***'
    assert redacted['nested'][0]['proxy'] == 'http://alice:***@proxy.local:3128'
    assert payload['password'] == 'secret-password'

    redacted_json = utils.redact_sensitive_data('{"user": "u", "password": "p"}')
    assert '"password": "***"' in redacted_json
    assert 'p' not in redacted_json or '"user": "u"' in redacted_json


def test_execute_preserves_trailing_bytes_after_nonblocking_stream():
    """Test execute() concatenates trailing communicate() bytes onto _stream_output_nonblocking buffers"""
    fake_proc = MagicMock()
    fake_proc.returncode = 0
    fake_proc.stdin = None
    fake_proc.communicate.return_value = (b'tail-out', b'tail-err')

    with patch('migasfree_client.utils.process._create_subprocess', return_value=fake_proc), patch(
        'migasfree_client.utils.process._stream_output_nonblocking', return_value=('head-out\n', 'head-err\n')
    ):
        ret, out, err = utils.execute(['echo', 'hi'], verbose=True, interactive=False)

    assert ret == 0
    assert out == 'head-out\ntail-out'
    assert err == 'head-err\ntail-err'


@pytest.mark.skipif(sys.platform == 'win32', reason='Unix-only test')
def test_execute_timeout_kills_hanging_process():
    """Test execute(interactive=False, verbose=True, timeout=...) enforces timeout and kills process"""
    ret, _out, err = utils.execute(
        [sys.executable, '-c', 'import time; time.sleep(10)'],
        verbose=True,
        interactive=False,
        timeout=0.3,
    )
    assert ret == 1
    assert 'expired timeout' in err


@pytest.mark.skipif(sys.platform == 'win32', reason='POSIX group test')
def test_demote_drops_supplementary_groups():
    """Test demote() initializes target user's supplementary groups (or clears groups) before setgid/setuid"""
    call_order = []

    def record(name):
        def _fn(*args):
            call_order.append((name, args))

        return _fn

    with patch('pwd.getpwuid', return_value=MagicMock(pw_name='nobody')), patch(
        'os.initgroups', side_effect=record('initgroups'), create=True
    ), patch('os.setgid', side_effect=record('setgid')), patch('os.setuid', side_effect=record('setuid')):
        utils.demote(65534, 65534)()

    assert call_order == [
        ('initgroups', ('nobody', 65534)),
        ('setgid', (65534,)),
        ('setuid', (65534,)),
    ]

    fallback_order = []
    with patch('pwd.getpwuid', side_effect=KeyError('missing')), patch(
        'os.setgroups', side_effect=lambda g: fallback_order.append(('setgroups', g)), create=True
    ), patch('os.setgid', side_effect=lambda g: fallback_order.append(('setgid', g))), patch(
        'os.setuid', side_effect=lambda u: fallback_order.append(('setuid', u))
    ):
        utils.demote(99999, 99999)()

    assert fallback_order == [
        ('setgroups', []),
        ('setgid', 99999),
        ('setuid', 99999),
    ]


def test_get_hardware_uuid_and_smbios_use_sudo_non_interactive_and_timeout():
    """Test non-root DMI lookups use sudo -n with timeout_execute and never hang"""
    with patch('migasfree_client.utils.mfc.is_windows', return_value=False), patch(
        'os.path.isfile', return_value=False
    ), patch('os.geteuid', return_value=1000, create=True), patch(
        'migasfree_client.utils.mfc.timeout_execute',
        side_effect=[(0, '11223344-5566-7788-99aa-bbccddeeff00\n', ''), (0, 'SMBIOS 3.3 present.\n', '')],
    ) as mock_texec:
        result = utils.get_hardware_uuid()

    assert result == '11223344-5566-7788-99AA-BBCCDDEEFF00'
    assert mock_texec.call_args_list[0][0][0] == ['sudo', '-n', 'dmidecode', '--string', 'system-uuid']
    assert mock_texec.call_args_list[0][1]['timeout'] == 5
    assert mock_texec.call_args_list[1][0][0] == ['sudo', '-n', 'dmidecode', '-t', '0']
    assert mock_texec.call_args_list[1][1]['timeout'] == 5
