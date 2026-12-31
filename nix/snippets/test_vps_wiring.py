"""vps-wiring must notice any two containers that can get each other's requests, in the repo and live, and nothing else.

usage: test_vps_wiring.py <vps-wiring>
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROGRAM = sys.argv[1]
SHELL = shutil.which("bash")
SHARED = "networks:\n  shared: {external: true}\n"


class Wiring(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.live = []

    def stack(self, name, *services, tail=SHARED, file="docker-compose.yml"):
        (self.dir / "compose" / name).mkdir(parents=True, exist_ok=True)
        (self.dir / "compose" / name / file).write_text("services:\n" + "".join(f"  {s}\n" for s in services) + tail)

    def container(self, owner, name, networks=None, ports=None, sites=""):
        shown = {net: {"Aliases": aliases} for net, aliases in (networks or {}).items()}
        bound = {f"{port}/tcp": [{"HostIp": "", "HostPort": str(port)}] for port in ports or []}
        self.live.append({"owner": owner, "name": f"/{name}", "networks": shown, "ports": bound, "sites": f"{sites} <no value>"})

    def run_it(self, *args):
        (self.dir / "live").write_text("".join(json.dumps(c) + "\n" for c in self.live))
        ssh = self.dir / "ssh"
        ssh.write_text(f"#!{SHELL}\ncat {self.dir}/live\n")
        ssh.chmod(0o755)
        env = {**os.environ, "PATH": f"{self.dir}:{os.environ['PATH']}"}
        env.pop("INVOCATION_ID", None)
        done = subprocess.run([PROGRAM, *args], capture_output=True, text=True, env=env)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(done.returncode, 1 if done.stderr else 0)
        return done.stdout, [line.split(": requests meant")[0] for line in done.stderr.splitlines()]

    def repo(self):
        return self.run_it("repo", self.dir / "compose", "10.9.8.7")

    def test_two_stacks_with_one_name_on_a_shared_network(self):
        self.stack("one", "web: {networks: [shared]}")
        for service in (
            "web: {networks: [shared]}",
            "other: {container_name: web, networks: [shared]}",
            "other: {networks: {shared: {aliases: [web]}}}",
        ):
            self.stack("two", service)
            two = service.split(":")[0]
            self.assertEqual(self.repo()[1], [f"name web is claimed by one/web and two/{two}"])

    def test_a_container_on_two_networks_that_both_have_the_name(self):
        both = "networks:\n  left: {external: true}\n  right: {external: true}\n"
        self.stack("one", "db: {networks: [left]}", tail=both)
        self.stack("two", "db: {networks: [right]}", tail=both)
        self.assertEqual(self.repo()[1], [])
        self.stack("three", "app: {networks: [left, right]}", tail=both)
        self.assertEqual(self.repo()[1], ["name db is claimed by one/db and two/db"])

    def test_two_stacks_on_one_port_however_it_is_written(self):
        self.stack("one", 'web: {ports: ["80:8080"]}', tail="")
        for port in ('"10.0.0.1:80:1"', '"${PORT:-80}:1/tcp"', "{published: 80, target: 1}"):
            self.stack("two", f"app: {{ports: [{port}]}}", tail="")
            self.assertEqual(self.repo()[1], ["port 80 is claimed by one/web and two/app"])

    def test_two_stacks_on_one_site(self):
        self.stack("one", 'web: {labels: {caddy: "https://a.${ZONE:-example.org}"}}', tail="")
        self.stack("two", 'app: {labels: ["caddy_1=https://b.example.org, https://a.example.org"]}', tail="")
        self.assertEqual(self.repo()[1], ["site https://a.example.org is claimed by one/web and two/app"])

    def test_stacks_that_stay_out_of_each_other_s_way(self):
        self.stack("one", 'web: {networks: [shared], ports: ["80:80"], labels: {caddy: "https://a.example.org"}}', "db: {}")
        self.stack("two", 'app: {networks: [shared], ports: ["81:80", "9000"], labels: {caddy: "https://b.example.org", caddy.reverse_proxy: "web:80"}}', "db: {}")
        self.assertEqual(self.repo()[1], [])

    def test_what_the_stacks_send_to_the_desktop(self):
        self.stack("one", 'web: {environment: {A: "http://10.9.8.7:7000/x", B: "${HOST:-10.9.8.7}:7001"}}', "# old: 10.9.8.7:7002", tail="")
        self.stack("two", "proxy_pass http://10.9.8.7:7000;", "at 110.9.8.7:7003", tail="", file="site.conf")
        self.assertEqual(json.loads(self.repo()[0]), {"7000": "one/docker-compose.yml, two/site.conf", "7001": "one/docker-compose.yml"})

    def test_the_running_containers(self):
        self.container("one/web", "web", {"shared": ["web"]}, [80], "https://a.example.org")
        self.container("two/app", "app", {"shared": ["app"]}, [81], "https://b.example.org")
        self.assertEqual(self.run_it("live")[1], [])
        self.container("", "byhand", {"shared": ["web"]}, [], "https://b.example.org")
        self.assertEqual(
            self.run_it("live")[1],
            ["name web is claimed by byhand and one/web", "site https://b.example.org is claimed by byhand and two/app"],
        )

    def test_a_stack_about_to_be_deployed_next_to_what_runs(self):
        self.container("old/web", "web", {"shared": ["web"]})
        self.container("new/app", "web2", {"shared": ["was-something-else"]})
        self.stack("new", "app: {networks: {shared: {aliases: [web]}}}")
        self.assertEqual(self.run_it("live", self.dir / "compose", "new")[1], ["name web is claimed by new/app and old/web"])
        self.stack("new", "app: {networks: [shared]}")
        self.assertEqual(self.run_it("live", self.dir / "compose", "new")[1], [])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
