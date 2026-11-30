import unittest
from unittest import mock

from pranataru_gateway import BackendClient, execute_system_shutdown, system_shutdown_ready


class RemoteShutdownTest(unittest.TestCase):
    def test_backend_client_uses_fixed_ack_endpoint(self):
        client = BackendClient("https://example.test/api/v1", "secret")
        client._request_json = mock.Mock(return_value={"status": "accepted"})

        accepted = client.iot_ack_shutdown("cmd_abc123")

        self.assertTrue(accepted)
        client._request_json.assert_called_once_with(
            "POST", "/iot/commands/shutdown/cmd_abc123/ack"
        )

    def test_shutdown_dry_run_never_starts_a_process(self):
        with mock.patch("pranataru_gateway.subprocess.run") as run:
            self.assertTrue(system_shutdown_ready(dry_run=True))
            self.assertTrue(execute_system_shutdown(dry_run=True))
            run.assert_not_called()

    def test_shutdown_permission_check_uses_fixed_command(self):
        completed = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch("pranataru_gateway.subprocess.run", return_value=completed) as run:
            self.assertTrue(system_shutdown_ready(dry_run=False))
            run.assert_called_once_with(
                ["/usr/bin/sudo", "-n", "-l", "/usr/sbin/shutdown", "-h", "now"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )

    def test_shutdown_uses_fixed_non_shell_command(self):
        completed = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch("pranataru_gateway.subprocess.run", return_value=completed) as run:
            self.assertTrue(execute_system_shutdown(dry_run=False))
            run.assert_called_once_with(
                ["/usr/bin/sudo", "-n", "/usr/sbin/shutdown", "-h", "now"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )


if __name__ == "__main__":
    unittest.main()
