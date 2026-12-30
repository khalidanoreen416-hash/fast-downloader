import os
import time
import socket
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# Custom Adapter jo har thread ko aik makhsoos Network (Wi-Fi ya USB) se jorta hai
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

class PlexoCloneDownloader:
    def __init__(self, root):
        self.root = root
        self.root.title("Multi-Network Combiner (Plexo Style)")
        self.root.geometry("540x360")
        self.root.resizable(False, False)

        # URL Input
        tk.Label(root, text="Direct Download Link (URL):", font=("Arial", 10, "bold")).pack(pady=(12, 4), anchor="w", padx=20)
        self.url_entry = tk.Entry(root, width=65)
        self.url_entry.pack(padx=20)

        # Active Networks Detection Frame
        net_frame = tk.LabelFrame(root, text="Active Internet Connections (Auto-Detected)", font=("Arial", 9, "bold"))
        net_frame.pack(pady=10, padx=20, fill="x")
        
        self.ip_list = self.get_active_ips()
        self.ip_vars = []
        
        if not self.ip_list:
            tk.Label(net_frame, text="Koi active network nahi mila! Default connection use hoga.", fg="red").pack(pady=5)
        else:
            for ip in self.ip_list:
                var = tk.BooleanVar(value=True)
                self.ip_vars.append((ip, var))
                tk.Checkbutton(net_frame, text=f"Network Adapter IP: {ip}", variable=var, font=("Arial", 9)).pack(anchor="w", padx=10)

        btn_refresh = tk.Button(net_frame, text="Refresh Networks", font=("Arial", 8), command=self.refresh_ui)
        btn_refresh.pack(anchor="e", padx=10, pady=4)

        # Threads & Speed Frame
        ctrl_frame = tk.Frame(root)
        ctrl_frame.pack(pady=5, padx=20, fill="x")
        tk.Label(ctrl_frame, text="Total Threads:").pack(side="left")
        self.threads_var = tk.IntVar(value=16)
        tk.Spinbox(ctrl_frame, from_=4, to=32, textvariable=self.threads_var, width=5).pack(side="left", padx=8)

        self.speed_label = tk.Label(ctrl_frame, text="Combined Speed: 0.00 MB/s", font=("Arial", 10, "bold"), fg="#d9534f")
        self.speed_label.pack(side="right")

        # Download Button
        self.btn_download = tk.Button(root, text="Combine Networks & Download", bg="#28a745", fg="white", font=("Arial", 10, "bold"), command=self.start_download)
        self.btn_download.pack(pady=8)

        # Progress Bar
        self.progress = ttk.Progressbar(root, orient="horizontal", length=500, mode="determinate")
        self.progress.pack(pady=4)
        self.status_label = tk.Label(root, text="Ready (Wi-Fi aur USB Tethering dono on rakhein)", fg="blue", font=("Arial", 9))
        self.status_label.pack()

    def get_active_ips(self):
        ips = []
        try:
            hostname = socket.gethostname()
            for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
                ip = info[4][0]
                if not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        return ips

    def refresh_ui(self):
        messagebox.showinfo("Info", "Naya network (jaise mobile USB) lagane ke baad app dobara kholein taake IP load ho jaye.")

    def start_download(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showerror("Error", "Download link paste karein!")
            return

        selected_ips = [ip for ip, var in self.ip_vars if var.get()]
        default_name = url.split("/")[-1].split("?")[0] or "combined_download.bin"
        save_path = filedialog.asksaveasfilename(initialfile=default_name)
        if not save_path:
            return

        self.btn_download.config(state="disabled")
        threading.Thread(target=self.download_manager, args=(url, save_path, selected_ips), daemon=True).start()

    def download_chunk(self, url, start, end, part_file, progress_list, index, source_ip):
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
                    progress_list[index] += len(chunk)

    def download_manager(self, url, save_path, selected_ips):
        headers_base = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0'}
        try:
            self.status_label.config(text="File details check ho rahi hain...")
            head = requests.head(url, headers=headers_base, allow_redirects=True, timeout=15)
            if 'content-length' not in head.headers:
                head = requests.get(url, headers=headers_base, stream=True, timeout=15)
                head.close()

            total_size = int(head.headers.get('content-length', 0))
            accept_ranges = head.headers.get('accept-ranges', 'none')
            num_threads = self.threads_var.get()

            if total_size == 0 or accept_ranges == 'none':
                messagebox.showwarning("Warning", "Yeh server multi-connection support nahi karta, single network se download hoga.")
                num_threads = 1

            self.progress["maximum"] = total_size if total_size > 0 else 100
            progress_list = [0] * num_threads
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
                    
                    # Har thread ko bari-bari mukhtalif Network IP assign karna
                    assigned_ip = selected_ips[i % len(selected_ips)] if selected_ips else None
                    
                    t = threading.Thread(target=self.download_chunk, args=(url, start, end, part_file, progress_list, i, assigned_ip))
                    threads.append(t)
                    t.start()

                while any(t.is_alive() for t in threads):
                    time.sleep(0.3)
                    now = time.time()
                    downloaded = sum(progress_list)
                    if now - last_time >= 0.5:
                        speed = ((downloaded - last_downloaded) / (1024 * 1024)) / (now - last_time)
                        self.speed_label.config(text=f"Combined Speed: {speed:.2f} MB/s")
                        last_time = now
                        last_downloaded = downloaded

                    self.progress["value"] = downloaded
                    percent = (downloaded / total_size) * 100
                    net_count = len(selected_ips) if selected_ips else 1
                    self.status_label.config(text=f"{net_count} Networks Combined | {percent:.1f}% ({downloaded / (1024*1024):.1f} / {total_size / (1024*1024):.1f} MB)")

                self.status_label.config(text="Files ko merge kiya ja raha hai...")
                with open(save_path, 'wb', buffering=4*1024*1024) as outfile:
                    for part_file in part_files:
                        with open(part_file, 'rb') as infile:
                            while True:
                                buf = infile.read(4*1024*1024)
                                if not buf:
                                    break
                                outfile.write(buf)
                        os.remove(part_file)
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
            self.speed_label.config(text="Combined Speed: Done!")
            self.status_label.config(text="Mukammal! Tamam networks ki speed se download ho gaya.", fg="green")
            messagebox.showinfo("Success", "File kamyabi se download ho gayi!")

        except Exception as e:
            self.status_label.config(text="Error aa gaya!", fg="red")
            messagebox.showerror("Error", f"Masla: {str(e)}")
        finally:
            self.btn_download.config(state="normal")

if __name__ == "__main__":
    root = tk.Tk()
    app = PlexoCloneDownloader(root)
    root.mainloop()
