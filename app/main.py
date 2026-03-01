from __future__ import annotations

import os
import socket

import uvicorn

from .api import create_app


def _port_is_in_use(host: str, port: int) -> bool:
    probe_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    try:
        with socket.create_connection((probe_host, port), timeout=0.3):
            return True
    except OSError:
        return False


def _select_port(host: str, preferred_port: int, max_fallbacks: int = 20) -> int:
    for candidate in range(preferred_port, preferred_port + max_fallbacks + 1):
        if not _port_is_in_use(host, candidate):
            return candidate
    raise RuntimeError(
        f"No available port found in range {preferred_port}-{preferred_port + max_fallbacks}."
    )


def _local_ipv4s() -> list[str]:
    ips: set[str] = set()
    try:
        host_name = socket.gethostname()
        for info in socket.getaddrinfo(host_name, None, family=socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                ips.add(ip)
    except OSError:
        pass

    if not ips:
        ips.add("127.0.0.1")
    return sorted(ips)


def main() -> None:
    config_path = os.getenv("LOCAL_LLM_CONFIG", "config.yaml")
    app = create_app(config_path)

    host = app.state.config_manager.get().server.host
    preferred_port = app.state.config_manager.get().server.port
    max_fallbacks = int(os.getenv("LOCAL_LLM_PORT_FALLBACKS", "20"))
    port = _select_port(host, preferred_port, max_fallbacks=max_fallbacks)

    print("Network (ipconfig summary):")
    for ip in _local_ipv4s():
        print(f"  IPv4 Address: {ip}")
    if port != preferred_port:
        print(f"Port {preferred_port} busy, using fallback port {port}.")
    print(f"Using server: http://{host}:{port}")

    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
