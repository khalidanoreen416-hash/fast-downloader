import os
import sys
import socket
import winreg
import requests
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager

class SourceIPAdapter(HTTPAdapter):
    def __init__(self, source_ip, **kwargs):
        self.source_ip = source_ip
        super().__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False):
        self.poolmanager = PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            source_address=(self.source_ip, 0)
        )

def register_protocol():
    try:
        exe_path = os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else os.path.abspath("downloader.py"))
        cmd = f'"{exe_path}" "%1"' if getattr(sys, 'frozen', False) else f'"{sys.executable}" "{exe_path}" "%1"'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\plexolite") as key:
            winreg.SetValue(key, "", winreg.REG_SZ, "URL:PlexoLite Protocol")
            winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")
            with winreg.CreateKey(key, r"shell\open\command") as cmd_key:
                winreg.SetValue(cmd_key, "", winreg.REG_SZ, cmd)
    except Exception:
        pass

def get_active_ips():
    ips = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return ips

def download_chunk(url, start, end, part_file, progress_list, index, source_ip, ip_bytes):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0',
        'Range': f'bytes={start}-{end}'
    }
    session = requests.Session()
    if source_ip:
        adapter = SourceIPAdapter(source_ip)
        session.mount('http://', adapter)
        session.mount('https://', adapter)

    r = session.get(url, headers=headers, stream=True, timeout=30)
    with open(part_file, 'wb', buffering=1024*1024) as f:
        for chunk in r.iter_content(chunk_size=131072):
            if chunk:
                f.write(chunk)
                size = len(chunk)
                progress_list[index] += size
                if source_ip in ip_bytes:
                    ip_bytes[source_ip] += size

def merge_parts(part_files, save_path):
    with open(save_path, 'wb', buffering=4*1024*1024) as outfile:
        for part_file in part_files:
            with open(part_file, 'rb') as infile:
                while True:
                    buf = infile.read(4*1024*1024)
                    if not buf:
                        break
                    outfile.write(buf)
            os.remove(part_file)
