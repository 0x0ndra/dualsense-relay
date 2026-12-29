"""Simulate installer decisions without invoking sudo or touching services."""

import contextlib
import io
import ipaddress
import json
import unittest
from unittest.mock import patch

import setup_relay as setup

NAME = "test.ts.net"
TAILNET = ipaddress.IPv4Network("100.64.0.0/10")
ADMIN = str(TAILNET[2])
STATUS = {
    "Self": {
        "DNSName": NAME + ".",
        "TailscaleIPs": [str(TAILNET[1])],
    },
    "CertDomains": [NAME],
    "BackendState": "Running",
}


class Setup(unittest.TestCase):
    def test_device_and_domain_checks(self):
        self.assertEqual(setup.host_name(STATUS), NAME)
        for override in (
            {"BackendState": "Stopped"},
            {"CertDomains": []},
            {"Self": {"DNSName": "example.org"}},
        ):
            with self.assertRaises(ValueError):
                setup.host_name({**STATUS, **override})
        self.assertEqual(setup.validate_admin(ADMIN, STATUS), ADMIN)
        for address in (
            "127.0.0.1",
            "::1",
            STATUS["Self"]["TailscaleIPs"][0],
            ADMIN + ";",
        ):
            with self.assertRaises(ValueError):
                setup.validate_admin(address, STATUS)

    def test_keep_existing_routes(self):
        self.assertFalse(setup.port_used({"TCP": {"443": {}}}))
        for occupied in [
            {"TCP": {"8443": {}}},
            {"Web": {"pi:8443": {}}},
            {"AllowFunnel": {"pi:8443": True}},
        ]:
            self.assertTrue(setup.port_used(occupied))
            self.assertTrue(setup.port_used({"Foreground": {"session": occupied}}))
        with (
            patch.object(setup, "read", side_effect=["{}", "LISTEN"]),
            self.assertRaises(ValueError),
        ):
            setup.check_port()

    def test_check_and_cancel_never_install(self):
        for args in (["setup.sh", "--check"], ["setup.sh"]):
            with (
                patch("sys.argv", args),
                patch.object(setup, "check", return_value=(NAME, STATUS)),
                patch("builtins.input", side_effect=[ADMIN, ""]),
                patch.object(setup, "run") as run,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                setup.main()
                run.assert_not_called()

    def test_build_unprivileged_and_serve_only_when_still_free(self):
        for collision in [False, True]:
            with (
                patch.object(
                    setup,
                    "read",
                    side_effect=["active", "UP RUNNING", json.dumps(STATUS)],
                ),
                patch.object(
                    setup,
                    "check_port",
                    side_effect=[None, ValueError()] if collision else [None, None],
                ),
                patch.object(setup, "run") as run,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                if collision:
                    with self.assertRaises(ValueError):
                        setup.install(NAME, ADMIN)
                    self.assertFalse(
                        any("serve" in call.args for call in run.call_args_list)
                    )
                else:
                    setup.install(NAME, ADMIN)
                    run.assert_called_with(
                        "sudo",
                        "tailscale",
                        "serve",
                        "--bg",
                        "--https=8443",
                        setup.TARGET,
                    )
                run.assert_any_call("./deploy/build.sh", str(setup.BUILD))
                run.assert_any_call(
                    "sudo",
                    "./panel/install.sh",
                    NAME + ":8443",
                    ADMIN,
                    str(setup.BUILD),
                )
