import ipaddress
import json
import socket
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Iterable, Optional
from dataclasses import dataclass
import urllib.request
import xml.etree.ElementTree as ET

_LOGGER = logging.getLogger(__name__)

SSDP_ADDR = "239.255.255.250"
SSDP_PORT = 1900
SSDP_TIMEOUT = 3

PROBE_TIMEOUT = 1.5
PROBE_WORKERS = 128
MAX_NETWORKS = 3
PRIVATE_NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]

# Use ssdp:all to find all UPnP devices, then filter for Samsung
# Samsung Frame TVs advertise as MediaRenderer, not RemoteControlReceiver
SEARCH_REQUEST = """M-SEARCH * HTTP/1.1\r
HOST: 239.255.255.250:1900\r
MAN: "ssdp:discover"\r
MX: 2\r
ST: ssdp:all\r
\r
"""


@dataclass
class DiscoveredTV:
    ip: str
    name: str
    model: Optional[str] = None


def _parse_ssdp_response(response: str) -> Optional[str]:
    """Extract LOCATION URL from SSDP response."""
    for line in response.split("\r\n"):
        if line.upper().startswith("LOCATION:"):
            return line.split(":", 1)[1].strip()
    return None


def _fetch_device_info(location_url: str) -> Optional[dict]:
    """Fetch device description XML and extract name/model."""
    try:
        with urllib.request.urlopen(location_url, timeout=2) as response:
            xml_data = response.read()

        root = ET.fromstring(xml_data)
        ns = {"upnp": "urn:schemas-upnp-org:device-1-0"}

        device = root.find(".//upnp:device", ns)
        if device is None:
            return None

        friendly_name = device.findtext("upnp:friendlyName", "", ns)
        model_name = device.findtext("upnp:modelName", "", ns)
        manufacturer = device.findtext("upnp:manufacturer", "", ns)

        # Only return Samsung devices
        if "samsung" not in manufacturer.lower():
            return None

        return {
            "name": friendly_name or model_name or "Samsung TV",
            "model": model_name
        }
    except Exception as e:
        _LOGGER.debug(f"Failed to fetch device info from {location_url}: {e}")
        return None


def _extract_ip_from_url(url: str) -> Optional[str]:
    """Extract IP address from URL like http://192.168.0.105:9197/dmr"""
    match = re.search(r"http://(\d+\.\d+\.\d+\.\d+)", url)
    return match.group(1) if match else None


def _discover_ssdp() -> list[DiscoveredTV]:
    """Ask the network with one multicast message. It does not leave a Docker bridge network."""
    _LOGGER.info("Starting SSDP discovery...")
    discovered = {}

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('', 0))  # Bind to any interface, random port for receiving responses
        sock.settimeout(SSDP_TIMEOUT)

        # Send discovery request
        sock.sendto(SEARCH_REQUEST.encode(), (SSDP_ADDR, SSDP_PORT))

        # Collect responses
        while True:
            try:
                data, addr = sock.recvfrom(1024)
                response = data.decode("utf-8", errors="ignore")

                location = _parse_ssdp_response(response)
                if location:
                    ip = _extract_ip_from_url(location)
                    if ip and ip not in discovered:
                        device_info = _fetch_device_info(location)
                        if device_info:
                            discovered[ip] = DiscoveredTV(
                                ip=ip,
                                name=device_info["name"],
                                model=device_info.get("model")
                            )
                            _LOGGER.info(f"Found TV: {device_info['name']} at {ip}")
            except socket.timeout:
                break

    except Exception as e:
        _LOGGER.error(f"SSDP discovery failed: {e}")
    finally:
        sock.close()

    return list(discovered.values())


def _own_address() -> Optional[str]:
    """The address of this machine in its network. Connecting a UDP socket sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect((SSDP_ADDR, SSDP_PORT))
            return sock.getsockname()[0]
        except OSError:
            return None


def home_networks(hints: Iterable[Optional[str]]) -> list[ipaddress.IPv4Network]:
    """The /24 networks around the hints. Only private addresses, because a header can hold any address."""
    networks = []
    for hint in hints:
        try:
            address = ipaddress.IPv4Address((hint or "").strip())
        except ValueError:
            continue
        if not any(address in net for net in PRIVATE_NETWORKS):
            continue
        network = ipaddress.ip_network(f"{address}/24", strict=False)
        if network not in networks:
            networks.append(network)
    return networks[:MAX_NETWORKS]


def _probe(ip: str) -> Optional[DiscoveredTV]:
    """Ask one address for the device information that each Samsung TV gives on port 8001."""
    try:
        with urllib.request.urlopen(f"http://{ip}:8001/api/v2/", timeout=PROBE_TIMEOUT) as response:
            device = json.loads(response.read(65536))["device"]
        if "samsung" not in str(device.get("type", "")).lower():
            return None
        return DiscoveredTV(ip=ip, name=device.get("name") or "Samsung TV", model=device.get("modelName"))
    except Exception:
        return None  # no TV at this address


def discover_tvs(hints: Iterable[Optional[str]] = ()) -> list[DiscoveredTV]:
    """Find Samsung TVs. hints: addresses in the home network, for example of the phone that asks."""
    addresses = [str(ip) for net in home_networks([*hints, _own_address()]) for ip in net.hosts()]
    _LOGGER.info(f"Searching for TVs: multicast and {len(addresses)} addresses")
    with ThreadPoolExecutor(max_workers=PROBE_WORKERS) as pool:
        multicast = pool.submit(_discover_ssdp)
        found = {tv.ip: tv for tv in pool.map(_probe, addresses) if tv}
        for tv in multicast.result():
            found.setdefault(tv.ip, tv)
    _LOGGER.info(f"Discovery complete, found {len(found)} TV(s)")
    return list(found.values())
