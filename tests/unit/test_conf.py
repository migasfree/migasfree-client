import os
import tempfile

from migasfree_client.cli.conf import MigasFreeConf


class TestMigasFreeConf:
    def setup_method(self):
        self.cmd = MigasFreeConf()

    def test_validate_server(self):
        assert self.cmd._validate_value('Server', 'migasfree.org') is True
        assert self.cmd._validate_value('Server', 'https://migasfree.org:443') is True
        assert self.cmd._validate_value('Server', 'http://migasfree.org') is True
        assert self.cmd._validate_value('Server', '') is False

    def test_validate_project(self):
        assert self.cmd._validate_value('Project', 'MIGASFREE') is True
        assert self.cmd._validate_value('Project', 'my-project.1') is True
        assert self.cmd._validate_value('Project', '') is False
        assert self.cmd._validate_value('Project', 'invalid project') is False

    def test_validate_computer_name(self):
        assert self.cmd._validate_value('Computer_Name', 'mcs-builder') is True
        assert self.cmd._validate_value('Computer_Name', 'my-pc.1') is True
        assert self.cmd._validate_value('Computer_Name', '') is True  # Empty to reset/disable
        assert self.cmd._validate_value('Computer_Name', 'invalid name') is False

    def test_validate_proxy(self):
        assert self.cmd._validate_value('Proxy', '') is True  # empty is valid (disables proxy)
        assert self.cmd._validate_value('Proxy', '192.168.1.1:3128') is True
        assert self.cmd._validate_value('Proxy', 'proxy.example.com:8080') is True
        assert self.cmd._validate_value('Proxy', 'http://proxy.example.com:3128') is True
        assert self.cmd._validate_value('Proxy', 'https://proxy.example.com:8443') is True
        assert self.cmd._validate_value('Proxy', 'http://proxy') is False
        assert self.cmd._validate_value('Proxy', 'proxy.example.com:70000') is False
        assert self.cmd._validate_value('Proxy', 'proxy.example.com') is False

    def test_set_config_value_new_file(self):
        with tempfile.NamedTemporaryFile(delete=False) as tf:
            conf_file = tf.name

        try:
            # File exists but is empty
            self.cmd._set_config_value(conf_file, 'client', 'Server', 'migasfree.org')
            with open(conf_file, encoding='utf-8') as f:
                content = f.read()
            assert '[client]' in content
            assert 'Server = migasfree.org' in content
        finally:
            os.unlink(conf_file)

    def test_set_config_value_existing_key(self):
        with tempfile.NamedTemporaryFile(delete=False, mode='w', encoding='utf-8') as tf:
            tf.write('[client]\n# comment\nServer = old.org\nProject = OLD\n')
            conf_file = tf.name

        try:
            self.cmd._set_config_value(conf_file, 'client', 'Server', 'new.org')
            with open(conf_file, encoding='utf-8') as f:
                content = f.read()
            assert 'Server = new.org' in content
            assert 'Server = old.org' not in content
            assert '# comment' in content
            assert 'Project = OLD' in content
        finally:
            os.unlink(conf_file)

    def test_set_config_value_commented_key(self):
        with tempfile.NamedTemporaryFile(delete=False, mode='w', encoding='utf-8') as tf:
            tf.write('[client]\n# Debug = True\nProject = OLD\n')
            conf_file = tf.name

        try:
            self.cmd._set_config_value(conf_file, 'client', 'Debug', 'False')
            with open(conf_file, encoding='utf-8') as f:
                content = f.read()
            assert '# Debug = True\nDebug = False' in content
            assert 'Project = OLD' in content
        finally:
            os.unlink(conf_file)

    def test_set_config_value_append_key(self):
        with tempfile.NamedTemporaryFile(delete=False, mode='w', encoding='utf-8') as tf:
            tf.write('[client]\nServer = migasfree.org\n')
            conf_file = tf.name

        try:
            self.cmd._set_config_value(conf_file, 'client', 'Project', 'NEW_PROJECT')
            with open(conf_file, encoding='utf-8') as f:
                content = f.read()
            assert 'Server = migasfree.org' in content
            assert 'Project = NEW_PROJECT' in content
        finally:
            os.unlink(conf_file)

    def test_set_config_value_reset_key(self):
        with tempfile.NamedTemporaryFile(delete=False, mode='w', encoding='utf-8') as tf:
            tf.write('[client]\nServer = migasfree.org\nComputer_Name = my-custom-pc\n')
            conf_file = tf.name

        try:
            self.cmd._set_config_value(conf_file, 'client', 'Computer_Name', '')
            with open(conf_file, encoding='utf-8') as f:
                content = f.read()
            assert 'Server = migasfree.org' in content
            assert '# Computer_Name = my-custom-pc' in content
            assert content == '[client]\nServer = migasfree.org\n# Computer_Name = my-custom-pc\n'
        finally:
            os.unlink(conf_file)

    def test_set_config_value_verify_hostname(self):
        with tempfile.NamedTemporaryFile(delete=False, mode='w', encoding='utf-8') as tf:
            tf.write('[client]\nServer = migasfree.org\n')
            conf_file = tf.name

        try:
            self.cmd._set_config_value(conf_file, 'client', 'Verify_Hostname', 'false')
            with open(conf_file, encoding='utf-8') as f:
                content = f.read()
            assert 'Verify_Hostname = False' in content
        finally:
            os.unlink(conf_file)

    def test_set_config_value_section_scoped_and_backslash(self):
        with tempfile.NamedTemporaryFile(delete=False, mode='w', encoding='utf-8') as tf:
            tf.write('[packager]\nServer = packager.org\n# Cache = old\n\n[client]\nProject = DEMO\n')
            conf_file = tf.name

        try:
            self.cmd._set_config_value(conf_file, 'client', 'Server', r'new\server\n1')
            self.cmd._set_config_value(conf_file, 'client', 'Cache', r'C:\temp\new')
            with open(conf_file, encoding='utf-8') as f:
                content = f.read()
            assert '[packager]\nServer = packager.org\n# Cache = old' in content
            assert r'Server = new\server\n1' in content
            assert r'Cache = C:\temp\new' in content
        finally:
            os.unlink(conf_file)

    def test_run_json_includes_port(self, monkeypatch):
        import json
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        monkeypatch.setattr('migasfree_client.cli.conf.utils.get_graphic_user', lambda _x: 'tux')
        monkeypatch.setattr('migasfree_client.cli.conf.utils.get_hardware_uuid', lambda: 'uuid-1')
        monkeypatch.setattr('migasfree_client.cli.conf.get_mtls_ca_file', lambda _s: '/tmp/ca.pem')

        self.cmd.console = MagicMock()
        self.cmd.migas_server = 'migasfree.org'
        self.cmd.migas_port = '8443'

        args = SimpleNamespace(
            json=True,
            server=None,
            project=None,
            auto_update_packages=None,
            manage_devices=None,
            upload_hardware=None,
            computer_name=None,
            debug_mode=None,
            package_proxy_cache=None,
            proxy=None,
            verify_hostname=None,
            debug=False,
        )
        self.cmd.run(args)

        printed = self.cmd.console.print.call_args[0][0]
        data = json.loads(printed)
        assert data['server'] == 'migasfree.org:8443'
