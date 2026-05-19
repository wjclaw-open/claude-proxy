# -*- coding: utf-8 -*-
"""Claude Code 中转代理 - GUI 管理界面"""
import tkinter as tk
from tkinter import messagebox, scrolledtext
import subprocess, threading, os, sys, time, signal
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.env"
PROXY_SCRIPT = SCRIPT_DIR / "proxy.py"


def load_config():
    cfg = {}
    if CONFIG_FILE.exists():
        for line in CONFIG_FILE.read_text("utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    return cfg


def save_config(cfg):
    lines = ["# Claude Code proxy config"]
    for k in ["RELAY_BASE_URL", "RELAY_API_KEY", "RELAY_MODEL", "PROXY_PORT", "DEBUG"]:
        if k in cfg:
            lines.append(f"{k}={cfg[k]}")
    CONFIG_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


class ProxyGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Claude Code 代理管理器")
        self.root.geometry("620x580")
        self.root.resizable(False, False)
        self.root.configure(bg="#1a1a2e")
        self.process = None
        self.running = False
        self._build_ui()
        self._load_settings()
        self._update_status()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        BG = "#1a1a2e"
        CARD = "#16213e"
        ACCENT = "#b478ff"
        TEXT = "#e0e0f0"
        DIM = "#8888aa"

        # ---- 标题栏 ----
        header = tk.Frame(self.root, bg=ACCENT, height=48)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="Claude Code 代理管理器", font=("Microsoft YaHei", 14, "bold"),
                 bg=ACCENT, fg="#fff").pack(side="left", padx=16)
        self.status_label = tk.Label(header, text="已停止", font=("Microsoft YaHei", 11),
                                     bg=ACCENT, fg="#ff6b6b")
        self.status_label.pack(side="right", padx=16)

        # ---- 设置区域 ----
        settings_frame = tk.LabelFrame(self.root, text=" 中转站配置 ", font=("Microsoft YaHei", 10, "bold"),
                                       bg=CARD, fg=TEXT, bd=1, relief="groove")
        settings_frame.pack(fill="x", padx=12, pady=(12, 6))

        fields = [
            ("中转站地址:", "RELAY_BASE_URL", "https://integrate.api.nvidia.com/v1"),
            ("API Key:", "RELAY_API_KEY", "32878188-4f24-489d-808b-ba859f5d27c5"),
            ("模型名称:", "RELAY_MODEL", "deepseek-v3-250324"),
            ("本地端口:", "PROXY_PORT", "8765"),
        ]
        self.entries = {}
        for label, key, default in fields:
            row = tk.Frame(settings_frame, bg=CARD)
            row.pack(fill="x", padx=10, pady=3)
            tk.Label(row, text=label, font=("Microsoft YaHei", 9), bg=CARD, fg=DIM,
                     width=12, anchor="w").pack(side="left")
            entry = tk.Entry(row, font=("Consolas", 10), bg="#0f1629", fg=TEXT,
                             insertbackground=TEXT, relief="flat", bd=4)
            entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
            if key == "RELAY_API_KEY":
                entry.config(show="*")
            self.entries[key] = entry

        # 按钮行
        btn_row = tk.Frame(settings_frame, bg=CARD)
        btn_row.pack(fill="x", padx=10, pady=(6, 10))
        self.save_btn = tk.Button(btn_row, text="保存配置", font=("Microsoft YaHei", 9, "bold"),
                                  bg="#2d4a7a", fg=TEXT, relief="flat", padx=14, pady=4,
                                  cursor="hand2", command=self._save_settings)
        self.save_btn.pack(side="left")
        self.show_key_btn = tk.Button(btn_row, text="显示Key", font=("Microsoft YaHei", 9),
                                      bg="#2d4a7a", fg=TEXT, relief="flat", padx=10, pady=4,
                                      cursor="hand2", command=self._toggle_key_visibility)
        self.show_key_btn.pack(side="left", padx=6)
        self._key_visible = False

        # ---- 控制按钮 ----
        ctrl_frame = tk.Frame(self.root, bg=BG)
        ctrl_frame.pack(fill="x", padx=12, pady=6)
        self.start_btn = tk.Button(ctrl_frame, text="启动代理", font=("Microsoft YaHei", 12, "bold"),
                                   bg="#1a8a4a", fg="#fff", relief="flat", padx=20, pady=8,
                                   cursor="hand2", command=self._start_proxy)
        self.start_btn.pack(side="left", expand=True, fill="x", padx=(0, 4))
        self.stop_btn = tk.Button(ctrl_frame, text="停止代理", font=("Microsoft YaHei", 12, "bold"),
                                  bg="#8a2a2a", fg="#fff", relief="flat", padx=20, pady=8,
                                  cursor="hand2", command=self._stop_proxy, state="disabled")
        self.stop_btn.pack(side="left", expand=True, fill="x", padx=(4, 4))
        self.claude_btn = tk.Button(ctrl_frame, text="启动 Claude", font=("Microsoft YaHei", 12, "bold"),
                                    bg="#2a5a8a", fg="#fff", relief="flat", padx=20, pady=8,
                                    cursor="hand2", command=self._start_claude, state="disabled")
        self.claude_btn.pack(side="left", expand=True, fill="x", padx=(4, 0))

        # ---- 使用说明 ----
        usage_frame = tk.LabelFrame(self.root, text=" 使用方法 ", font=("Microsoft YaHei", 10, "bold"),
                                    bg=CARD, fg=TEXT, bd=1, relief="groove")
        usage_frame.pack(fill="x", padx=12, pady=6)
        self.usage_text = tk.Label(usage_frame, font=("Consolas", 9), bg=CARD, fg=DIM,
                                   anchor="w", justify="left", padx=10, pady=6)
        self.usage_text.pack(fill="x")

        # ---- 日志 ----
        log_frame = tk.LabelFrame(self.root, text=" 运行日志 ", font=("Microsoft YaHei", 10, "bold"),
                                  bg=CARD, fg=TEXT, bd=1, relief="groove")
        log_frame.pack(fill="both", expand=True, padx=12, pady=(6, 12))
        self.log_area = scrolledtext.ScrolledText(log_frame, font=("Consolas", 9),
                                                   bg="#0a0f1e", fg="#88cc88",
                                                   insertbackground=TEXT, relief="flat",
                                                   bd=4, height=8, wrap="word")
        self.log_area.pack(fill="both", expand=True, padx=6, pady=6)
        self.log_area.config(state="disabled")

    def _load_settings(self):
        cfg = load_config()
        for key, entry in self.entries.items():
            entry.delete(0, "end")
            entry.insert(0, cfg.get(key, ""))
        defaults = {
            "RELAY_BASE_URL": "https://integrate.api.nvidia.com/v1",
            "RELAY_MODEL": "deepseek-v3-250324",
            "PROXY_PORT": "8765",
        }
        for key, default in defaults.items():
            if not self.entries[key].get():
                self.entries[key].insert(0, default)
        self._update_usage()

    def _save_settings(self):
        cfg = {}
        for key, entry in self.entries.items():
            cfg[key] = entry.get().strip()
        if not cfg.get("RELAY_API_KEY"):
            messagebox.showwarning("提示", "请填写 API Key")
            return
        save_config(cfg)
        self._log("[配置] 已保存到 config.env")
        self._update_usage()
        messagebox.showinfo("成功", "配置已保存！重启代理后生效。")

    def _toggle_key_visibility(self):
        self._key_visible = not self._key_visible
        entry = self.entries["RELAY_API_KEY"]
        entry.config(show="" if self._key_visible else "*")
        self.show_key_btn.config(text="隐藏Key" if self._key_visible else "显示Key")

    def _update_usage(self):
        port = self.entries["PROXY_PORT"].get().strip() or "8768"
        text = f"1. 填写配置 → 保存配置\n2. 点击「启动代理」\n3. 代理运行后，点击「启动 Claude」"
        self.usage_text.config(text=text)

    def _update_status(self):
        if self.running and self.process and self.process.poll() is None:
            self.status_label.config(text="运行中", fg="#4ade80")
            self.start_btn.config(state="disabled", bg="#1a4a2a")
            self.stop_btn.config(state="normal", bg="#8a2a2a")
            self.claude_btn.config(state="normal", bg="#2a5a8a")
        else:
            self.running = False
            self.process = None
            self.status_label.config(text="已停止", fg="#ff6b6b")
            self.start_btn.config(state="normal", bg="#1a8a4a")
            self.stop_btn.config(state="disabled", bg="#4a2a2a")
            self.claude_btn.config(state="disabled", bg="#1a3a5a")
        self.root.after(1000, self._update_status)

    def _start_proxy(self):
        if self.running:
            return
        self._save_settings_silent()
        self._log("[启动] 正在启动代理...")
        try:
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
            self.process = subprocess.Popen(
                [sys.executable, str(PROXY_SCRIPT)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                cwd=str(SCRIPT_DIR),
                creationflags=creationflags,
                bufsize=1, universal_newlines=True,
                encoding="utf-8", errors="replace",
            )
            self.running = True
            self._log(f"[启动] PID: {self.process.pid}")
            self._patch_settings()
            t = threading.Thread(target=self._read_output, daemon=True)
            t.start()
        except Exception as e:
            self._log(f"[错误] 启动失败: {e}")
            messagebox.showerror("错误", f"启动失败: {e}")

    def _read_output(self):
        try:
            for line in self.process.stdout:
                line = line.rstrip()
                if line:
                    self.root.after(0, self._log, line)
        except Exception:
            pass

    def _stop_proxy(self):
        if not self.running or not self.process:
            return
        self._log("[停止] 正在停止代理...")
        try:
            if sys.platform == "win32":
                self.process.send_signal(signal.CTRL_BREAK_EVENT)
                time.sleep(0.3)
                if self.process.poll() is None:
                    self.process.terminate()
            else:
                self.process.terminate()
            self.process.wait(timeout=3)
        except Exception as e:
            self._log(f"[停止] 强制结束: {e}")
            try:
                self.process.kill()
            except:
                pass
        self.running = False
        self.process = None
        self._restore_settings()
        self._log("[停止] 代理已停止")

    def _patch_settings(self):
        """备份 settings.json 并写入代理配置。"""
        import json, shutil
        settings_path = Path.home() / ".claude" / "settings.json"
        backup_path = Path.home() / ".claude" / "settings.json.bak"
        if not settings_path.exists():
            self._log("[配置] settings.json 不存在，跳过")
            return
        try:
            with open(settings_path, "r", encoding="utf-8-sig") as f:
                cfg = json.load(f)
            shutil.copy2(str(settings_path), str(backup_path))
            self._log("[配置] 已备份 settings.json")

            port = self.entries["PROXY_PORT"].get().strip() or "8765"
            model = self.entries["RELAY_MODEL"].get().strip() or "deepseek-ai/deepseek-v4-flash"
            cfg["env"] = {
                "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{port}",
                "ANTHROPIC_AUTH_TOKEN": "dummy-proxy-key",
                "ANTHROPIC_MODEL": model,
                "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
                "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
                "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
            }
            with open(settings_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
            self._log(f"[配置] settings.json 已写入代理配置 (端口:{port}, 模型:{model})")
        except Exception as e:
            self._log(f"[错误] 修改 settings.json 失败: {e}")

    def _restore_settings(self):
        """从备份恢复 settings.json。"""
        import shutil
        settings_path = Path.home() / ".claude" / "settings.json"
        backup_path = Path.home() / ".claude" / "settings.json.bak"
        if backup_path.exists():
            try:
                shutil.copy2(str(backup_path), str(settings_path))
                backup_path.unlink()
                self._log("[配置] settings.json 已恢复原始配置")
            except Exception as e:
                self._log(f"[错误] 恢复 settings.json 失败: {e}")

    def _start_claude(self):
        try:
            subprocess.Popen(["claude.cmd"], creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0)
            self._log("[Claude] 已启动 Claude Code")
        except Exception as e:
            self._log(f"[错误] 启动 Claude 失败: {e}")
            messagebox.showerror("错误", f"启动 Claude 失败: {e}")

    def _save_settings_silent(self):
        cfg = {}
        for key, entry in self.entries.items():
            cfg[key] = entry.get().strip()
        if cfg.get("RELAY_API_KEY"):
            save_config(cfg)

    def _log(self, text):
        timestamp = time.strftime("%H:%M:%S")
        self.log_area.config(state="normal")
        self.log_area.insert("end", f"[{timestamp}] {text}\n")
        self.log_area.see("end")
        self.log_area.config(state="disabled")

    def _on_close(self):
        if self.running:
            if messagebox.askyesno("确认", "代理正在运行，确定退出吗？"):
                self._stop_proxy()
                self.root.destroy()
        else:
            self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ProxyGUI().run()
