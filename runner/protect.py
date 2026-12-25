"""The three protections, and the check that they really work. Runs on a GitHub runner only (it changes the machine)."""
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time

import winuser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = "C:\\ar"  # app\ and venv\ are made by the workflow; tools\, data\, io\ are made here
USER = "arapp"
V6_TARGET = "2001:db8:99::1"  # documentation address; a local route is made for the test


def ps(script, env=None):
    # the workflow's shell is PowerShell 7: its module path would break Windows PowerShell
    base = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                           "$ErrorActionPreference='Stop';" + script],
                          capture_output=True, text=True, env={**base, **(env or {})})
    if done.returncode:
        raise RuntimeError("powershell: " + script[:200] + "\n" + done.stdout + done.stderr)
    return done.stdout.strip()


class Guard:
    """`disable` ("user", "private" or "network") leaves one protection out, to prove that the check then stops."""

    def __init__(self, disable, log):
        if os.environ.get("GITHUB_ACTIONS") != "true":
            raise RuntimeError("only on a GitHub runner")
        self.disable, self.log = disable, log
        self.password = "Aa1-" + secrets.token_urlsafe(18)
        self.user = None  # the app user's name once made
        self.sid = ""
        self.dns = None
        self.servers, self.upstream = [], ""

    def prepare(self):
        for name in ("tools", "data", "io"):
            os.makedirs(os.path.join(ROOT, name), exist_ok=True)
        for name in ("as_app.py", "probe.py"):
            shutil.copy(os.path.join(HERE, name), os.path.join(ROOT, "tools", name))

    # ---- a. separate user without administrator rights
    def make_user(self):
        if self.disable == "user":
            return
        ps("$p = ConvertTo-SecureString $env:ARP -AsPlainText -Force;"
           "New-LocalUser -Name %s -Password $p -PasswordNeverExpires | Out-Null;"
           "Add-LocalGroupMember -SID S-1-5-32-545 -Member %s" % (USER, USER), {"ARP": self.password})
        self.user = USER
        self.sid = ps("(Get-LocalUser %s).SID.Value" % USER)
        admins = "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"
        self._icacls(ROOT, "/inheritance:r", "/grant:r", *admins, "*%s:(OI)(CI)RX" % self.sid)
        self._icacls(os.path.join(ROOT, "io"), "/grant", "*%s:(OI)(CI)M" % self.sid)

    def _icacls(self, path, *args):
        subprocess.run(["icacls", path, *args], check=True, capture_output=True)

    # ---- b. the runner's files are closed to the app user
    def runner_folder(self):
        path = ps("(Get-Process Runner.Worker | Select-Object -First 1).Path")
        return os.path.dirname(os.path.dirname(path))

    def write_targets(self):
        """Folders whose code the runner or the app loads: the app user must not be able to add to them."""
        return {"runner_python": sys.base_prefix,
                "runner_python_packages": os.path.join(sys.base_prefix, "Lib", "site-packages"),
                "app_code": os.path.join(ROOT, "app"),
                "app_packages": os.path.join(ROOT, "venv", "Lib", "site-packages")}

    def make_private(self):
        if self.disable == "private" or not self.user:
            return
        # the runner's Python stays readable (the probe runs on it) but takes no new or changed files
        self._icacls(sys.base_prefix, "/deny", "*%s:(OI)(CI)(WD,AD,WEA,WA,DC,DE,WDAC,WO)" % self.sid, "/C", "/Q")
        work_drive = os.path.dirname(os.path.dirname(os.environ["GITHUB_WORKSPACE"]))
        for path in (work_drive, self.runner_folder()):
            done = subprocess.run(["icacls", path, "/deny", "*%s:(OI)(CI)F" % self.sid, "/C", "/Q"],
                                  capture_output=True, text=True)
            self.log.append("icacls %s -> %s %s" % (path, done.returncode, done.stdout[-500:]))

    # ---- c. no outgoing internet
    def add_v6_route(self):
        """The runner has no IPv6 internet: make a route so that sending works before the block."""
        ps("$i = (Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object RouteMetric | Select-Object -First 1).ifIndex;"
           "New-NetIPAddress -InterfaceIndex $i -IPAddress 2001:db8:77::2 -PrefixLength 64 | Out-Null;"
           "New-NetNeighbor -InterfaceIndex $i -IPAddress 2001:db8:77::1 -LinkLayerAddress 00-00-5E-00-53-01 | Out-Null;"
           "New-NetRoute -InterfaceIndex $i -DestinationPrefix %s/128 -NextHop 2001:db8:77::1 | Out-Null;"
           "Start-Sleep 4" % V6_TARGET)

    def block_network(self):
        if self.disable == "network":
            return
        # for the whole machine: file sharing and local name broadcasts and ping, which the system sends itself
        rules = ["-Protocol TCP -RemotePort 445,139", "-Protocol UDP -RemotePort 137,138,5353,5355",
                 "-Protocol ICMPv4 -IcmpType 8", "-Protocol ICMPv6 -IcmpType 128"]
        if self.sid:  # everything the app user and its child processes send
            rules.append("-LocalUser 'D:(A;;CC;;;%s)'" % self.sid)
        ps("Set-NetFirewallProfile -All -Enabled True -DefaultInboundAction Allow -DefaultOutboundAction Allow "
           "-NotifyOnListen False;" + "".join(
               "New-NetFirewallRule -DisplayName ar-%d -Direction Outbound -Action Block %s | Out-Null;" % (n, rule)
               for n, rule in enumerate(rules)))
        ps("Stop-Service bits -Force; Set-Service bits -StartupType Disabled")
        # names are looked up by a system service, not by the app user: so the machine's name server is filtered
        upstream = ps("Get-DnsClientServerAddress -AddressFamily IPv4 | ForEach-Object ServerAddresses | "
                      "Where-Object { $_ -ne '127.0.0.1' } | Select-Object -First 1")
        self.upstream = upstream
        self.start_filter()
        # remember the name servers of each interface, to give them back exactly
        self.servers = json.loads(ps(
            "ConvertTo-Json -Compress @(Get-DnsClientServerAddress -AddressFamily IPv4 | Where-Object { "
            "$_.ServerAddresses -and $_.InterfaceAlias -notlike 'Loopback*' } | ForEach-Object { "
            "@{ i = $_.InterfaceIndex; s = @($_.ServerAddresses) } })"))
        for one in self.servers:
            ps("Set-DnsClientServerAddress -InterfaceIndex %d -ServerAddresses 127.0.0.1,::1" % one["i"])
        ps("Clear-DnsClientCache")

    def restore(self):
        """Stop the app user's processes and give the runner its name server back, so that results can be uploaded."""
        if self.user:
            winuser.kill_user(self.user)
        if not self.dns:
            return
        for one in self.servers:
            ps("Set-DnsClientServerAddress -InterfaceIndex %d -ResetServerAddresses" % one["i"])
            ps("Set-DnsClientServerAddress -InterfaceIndex %d -ServerAddresses %s" % (one["i"], ",".join(one["s"])))
        ps("Clear-DnsClientCache")
        # The filter is stopped only when names resolve without it: otherwise it stays and serves the upload.
        for _ in range(10):
            try:
                socket.getaddrinfo("github.com", 443)
                break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("names do not resolve after the restore")
        self.dns.kill()
        self.dns.wait()
        try:
            ps("Clear-DnsClientCache")
            socket.getaddrinfo("results-receiver.actions.githubusercontent.com", 443)
        except OSError:  # the restore did not take: start the filter again
            self.log.append("restore failed, filter started again")
            self.start_filter()
            ps(";".join("Set-DnsClientServerAddress -InterfaceIndex %d -ServerAddresses 127.0.0.1,::1" % one["i"]
                        for one in self.servers) + ";Clear-DnsClientCache")

    def start_filter(self):
        self.dns = subprocess.Popen([sys.executable, os.path.join(HERE, "dnsfilter.py"), self.upstream],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if self.dns.stdout.readline().strip() != b"ready":
            raise RuntimeError("name filter did not start")

    # ---- the check
    def probe(self, phase, spec, direct=False):
        spec_path = os.path.join(ROOT, "tools", "spec-%s.json" % phase)
        out = os.path.join(ROOT, "io", "probe-%s.json" % phase)
        with open(spec_path, "w") as f:
            json.dump(spec, f)
        args = [os.path.join(ROOT, "tools", "probe.py"), spec_path, out]
        # The probe never uses the app's Python or packages: the runner's own Python, isolated and without site
        # packages (-I -S), so that no .pth file or installed module takes part.
        command = [sys.executable, "-I", "-S"] + args
        if direct or not self.user:
            done = subprocess.run(command, capture_output=True, timeout=120)
            code = done.returncode
        else:
            code = winuser.spawn(self.user, self.password, command, ROOT).wait(120)
        if code != 0:
            raise RuntimeError("probe %s ended with %s" % (phase, code))
        with open(out) as f:
            return json.load(f)

    def apply_and_check(self, private_files, processes):
        """Apply all three, then prove them from inside the app user's account. Returns (ok, report)."""
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(20)

        def accept():
            while True:
                listener.accept()[0].close()

        threading.Thread(target=accept, daemon=True).start()
        self.prepare()
        files = dict(private_files, runner_folder=self.runner_folder())
        spec = {"files": files, "processes": processes, "ipv6": V6_TARGET, "write": self.write_targets(),
                "loopback_port": listener.getsockname()[1]}
        report = {"disabled": self.disable}
        control = report["control_as_runner"] = self.probe("control", spec, direct=True)
        self.add_v6_route()
        self.make_user()
        before = report["before_block"] = self.probe("before", spec)
        self.make_private()
        self.block_network()
        time.sleep(3)
        after = report["after"] = self.probe("after", spec)
        # A blocked TCP connect is refused by Windows (10013); a blocked UDP message is dropped without an error.
        # The runner has no IPv6 internet: before the block a connect leaves and times out, after it is refused.
        # The IPv6 UDP send is recorded only, because it shows no difference.
        report["checks"] = {
            "user": bool(self.user) and after["user"].lower() == USER and not after["admin"],
            "private": all(v["ok"] for v in control["read"].values())
            and all(not v["ok"] and v["error"] == "PermissionError" for v in after["read"].values())
            and all(v["ok"] for v in control["write"].values())
            and all(not v["ok"] and v["error"] == "PermissionError" for v in after["write"].values()),
            "network": all(before["net"][k]["ok"] for k in ("by_name", "ipv4", "own_dns_query"))
            and before["net"]["ipv6_tcp"].get("error") == "TimeoutError"
            and not any(after["net"][k]["ok"] for k in ("by_name", "ipv4", "ipv6_tcp", "own_dns_query"))
            and all(after["net"][k]["code"] == 10013 for k in ("ipv4", "ipv6_tcp"))
            and before["loopback"]["ok"] and after["loopback"]["ok"],
        }
        return all(report["checks"].values()), report
