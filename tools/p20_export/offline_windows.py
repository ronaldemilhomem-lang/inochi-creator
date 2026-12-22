"""Teste exclusivo da VM Windows descartável do GitHub Actions."""
from contextlib import contextmanager
import os
import socket
import subprocess
from uuid import uuid4

PROBE = """
const s = require('node:net').connect(443, process.argv[1]);
s.setTimeout(8000);
s.once('connect', () => { console.log('connected'); s.destroy(); });
s.once('timeout', () => { console.log('timeout'); s.destroy(); });
s.once('error', e => console.log(e.code));
"""


def probe(node, address):
    result = subprocess.run([str(node), "-e", PROBE, address], capture_output=True,
                            text=True, timeout=15, check=True,
                            env={"SystemRoot": os.environ["SystemRoot"], "PATH": ""})
    return result.stdout.strip()


def firewall(node, name, create):
    command = (
        "New-NetFirewallRule -Name $env:P20_RULE -DisplayName $env:P20_RULE "
        "-Direction Outbound -Program $env:P20_PROGRAM -Action Block | Out-Null"
        if create else
        "Remove-NetFirewallRule -Name $env:P20_RULE"
    )
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                    "$ErrorActionPreference = 'Stop'; " + command],
                   env=dict(os.environ, P20_RULE=name, P20_PROGRAM=str(node)),
                   check=True, timeout=60)


@contextmanager
def blocked(node):
    if os.name != "nt" or os.environ.get("P20_RUNNER") != "github-hosted":
        raise RuntimeError("Teste restrito à VM Windows hospedada pelo GitHub")
    # A conexão de controle abre TCP sem transmitir o documento ou enviar HTTP.
    print("P20 Windows aplicativo", node, flush=True)
    address = socket.gethostbyname("github.com")
    name = "P20-PSD-" + uuid4().hex
    if probe(node, address) != "connected":
        raise RuntimeError("Sem conexão de controle antes do bloqueio")
    firewall(node, name, True)
    try:
        for phase in ("antes", "depois"):
            status = probe(node, address)
            print("P20 Windows", phase, status, flush=True)
            if status not in ("EACCES", "EPERM"):
                raise RuntimeError("Bloqueio não confirmado: " + status)
            if phase == "antes":
                yield
    finally:
        firewall(node, name, False)
    if probe(node, address) != "connected":
        raise RuntimeError("Conexão de controle não restabelecida")
    print("P20 Windows: regra temporária removida e conexão confirmada", flush=True)
