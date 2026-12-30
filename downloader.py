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
import os
import sys
import time
import threading
import urllib.parse
import requests
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from engine import register_protocol, get_active_ips, download_chunk, merge_parts

class PlexoLiteDownloader:
    def __init__(self, root, initial_url=""):
        self.root = root
        self.root.title("PlexoLite Multi-Network Downloader")
        self.root.geometry("560x440")
        self.root.resizable(False, False)

        if os.path.exists("app_icon.ico"):
            try:
                self.root.iconbitmap("app_icon.ico")
            except Exception:
                pass

        register_protocol()

        tk.Label(root, text="Direct Download Link (URL):", font=("Arial", 10, "bold")).pack(pady=(12, 4), anchor="w", padx=20)
        self.url_entry = tk.Entry(root, width=68)
        self.url_entry.pack(padx=20)
        if initial_url:
            self.url_entry.insert(0, initial_url)

        self.net_frame = tk.LabelFrame(root, text="Active Internet Connections (Har Network ka Live Data)", font=("Arial", 9, "bold"))
        self.net_frame.pack(pady=10, padx=20, fill="x")
        
        self.ip_vars = []
        self.ip_labels = {}
        self.load_networks()

        ctrl_frame = tk.Frame(root)
        ctrl_frame.pack(pady=5, padx=20, fill="x")
        tk.Label(ctrl_frame, text="Total Threads:").pack(side="left")
        self.threads_var = tk.IntVar(value=24)
        tk.Spinbox(ctrl_frame, from_=4, to=32, textvariable=self.threads_var, width=5).pack(side="left", padx=8)

        self.speed_label = tk.Label(ctrl_frame, text="Total Speed: 0.00 MB/s", font=("Arial", 10, "bold"), fg="#d9534f")
        self.speed_label.pack(side="right")

        self.btn_download = tk.Button(root, text="Combine Networks & Start Download", bg="#28a745", fg="white", font=("Arial", 10, "bold"), command=self.start_download)
        self.btn_download.pack(pady=10)

        self.progress = ttk.Progressbar(root, orient="horizontal", length=520, mode="determinate")
        self.progress.pack(pady=4)
        self.status_label = tk.Label(root, text="Ready (Browser Extension Connected)", fg="blue", font=("Arial", 9))
        self.status_label.pack(pady=4)

    def load_networks(self):
        for widget in self.net_frame.winfo_children():
            widget.destroy()
        self.ip_vars.clear()
        self.ip_labels.clear()

        ips = get_active_ips()
        if not ips:
            tk.Label(self.net_frame, text="Koi active network nahi mila!", fg="red").pack(pady=5)
        else:
            for ip in ips:
                row = tk.Frame(self.net_frame)
                row.pack(fill="x", padx=10, pady=2)
                var = tk.BooleanVar(value=True)
                self.ip_vars.append((ip, var))
                tk.Checkbutton(row, text=f"IP: {ip}", variable=var, font=("Arial", 9, "bold")).pack(side="left")
                lbl = tk.Label(row, text="Downloaded: 0.0 MB", fg="gray", font=("Arial", 9))
                lbl.pack(side="right")
                self.ip_labels[ip] = lbl

        tk.Button(self.net_frame, text="Refresh Networks", font=("Arial", 8), command=self.load_networks).pack(anchor="e", padx=10, pady=4)

    def start_download(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showerror("Error", "Download link paste karein!")
            return

        selected_ips = [ip for ip, var in self.ip_vars if var.get()]
        default_name = url.split("/")[-1].split("?")[0] or "combined_file.bin"
        save_path = filedialog.asksaveasfilename(initialfile=default_name)
        if not save_path:
            return

        self.btn_download.config(state="disabled")
        threading.Thread(target=self.download_manager, args=(url, save_path, selected_ips), daemon=True).start()

    def download_manager(self, url, save_path, selected_ips):
        headers_base = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0'}
        try:
            self.status_label.config(text="Server se rabta ho raha hai...")
            head = requests.head(url, headers=headers_base, allow_redirects=True, timeout=15)
            if 'content-length' not in head.headers:
                head = requests.get(url, headers=headers_base, stream=True, timeout=15)
                head.close()

            total_size = int(head.headers.get('content-length', 0))
            accept_ranges = head.headers.get('accept-ranges', 'none')
            num_threads = self.threads_var.get()

            if total_size == 0 or accept_ranges == 'none':
                messagebox.showwarning("Warning", "Yeh server multi-connection support nahi karta.")
                num_threads = 1

            self.progress["maximum"] = total_size if total_size > 0 else 100
            progress_list = [0] * num_threads
            ip_bytes = {ip: 0 for ip in selected_ips}
            threads = []
            part_files = []
            last_time = time.time()
            last_downloaded = 0

            if num_threads > 1:
                chunk_size = total_size // num_threads
                for i in range(num_threads):
                    start = i * chunk_size
                    end = total_size - 1 if i == num_threads - 1 else (start + chunk_size - 1)
                    part_file = f"{save_path}.part{i}"
                    part_files.append(part_file)
                    assigned_ip = selected_ips[i % len(selected_ips)] if selected_ips else None
                    t = threading.Thread(target=download_chunk, args=(url, start, end, part_file, progress_list, i, assigned_ip, ip_bytes))
                    threads.append(t)
                    t.start()

                while any(t.is_alive() for t in threads):
                    time.sleep(0.3)
                    now = time.time()
                    downloaded = sum(progress_list)
                    for ip, b_count in ip_bytes.items():
                        if ip in self.ip_labels:
                            self.ip_labels[ip].config(text=f"Downloaded: {b_count / (1024*1024):.1f} MB", fg="green")
                    if now - last_time >= 0.5:
                        speed = ((downloaded - last_downloaded) / (1024 * 1024)) / (now - last_time)
                        self.speed_label.config(text=f"Total Speed: {speed:.2f} MB/s")
                        last_time = now
                        last_downloaded = downloaded
                    self.progress["value"] = downloaded
                    percent = (downloaded / total_size) * 100
                    self.status_label.config(text=f"{len(selected_ips)} Networks Active | {percent:.1f}% ({downloaded / (1024*1024):.1f} / {total_size / (1024*1024):.1f} MB)")

                self.status_label.config(text="Files ko jora ja raha hai...")
                merge_parts(part_files, save_path)
            else:
                with requests.get(url, headers=headers_base, stream=True) as r:
                    downloaded = 0
                    with open(save_path, 'wb') as f:
                        for chunk in r.iter_content(chunk_size=131072):
                            if chunk:
                                f.write(chunk)
                                downloaded += len(chunk)
                                if total_size > 0:
                                    self.progress["value"] = downloaded

            self.progress["value"] = self.progress["maximum"]
            self.speed_label.config(text="Total Speed: Done!")
            self.status_label.config(text="Download Mukammal Ho Gaya!", fg="green")
            messagebox.showinfo("Success", "File kamyabi se download ho gayi!")

        except Exception as e:
            self.status_label.config(text="Error aa gaya!", fg="red")
            messagebox.showerror("Error", f"Masla: {str(e)}")
        finally:
            self.btn_download.config(state="normal")

if __name__ == "__main__":
    incoming_url = ""
    if len(sys.argv) > 1 and sys.argv[1].startswith("plexolite://"):
        raw = sys.argv[1].replace("plexolite://", "", 1)
        incoming_url = urllib.parse.unquote(raw)
    root = tk.Tk()
    app = PlexoLiteDownloader(root, incoming_url)
    root.mainloop()
