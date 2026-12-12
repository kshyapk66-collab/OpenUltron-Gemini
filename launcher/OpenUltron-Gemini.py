"""OpenUltron-Gemini launcher (Windows desktop window, not a browser).

First run: asks the user for their own Gemini API key in a masked dialog and
saves it to ~/.openjarvis/cloud-keys.env (GEMINI_API_KEY). The key is never
shown again, never logged, and never sent anywhere except Google's Gemini
endpoint by OpenUltron itself. Then installs prerequisites (winget), clones
OpenUltron to %USERPROFILE%\\OpenUltron, applies the Gemini patch, installs
Python/frontend deps, pulls the local fallback model, and launches Ultron.
Later runs take a fast path straight to launch.
Original project: codeWithNitish01/OpenUltron (Apache-2.0), on OpenJarvis.
Wake word stays "Ultron". No 4LE rebrand.
"""

from __future__ import annotations

import importlib.util
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

REPO_URL = "https://github.com/codeWithNitish01/OpenUltron.git"
REPO = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "OpenUltron"
HOME_DIR = Path.home() / ".openjarvis"
KEYS = HOME_DIR / "cloud-keys.env"
LOG = HOME_DIR / "openultron-gemini-launcher.log"
STATE = HOME_DIR / "openultron-gemini-state.json"
PATCH_VERSION = "1"
LOCAL_MODEL = "qwen3.5:2b"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PREREQS = [
    ("git", "Git.Git", "Git"),
    ("python", "Python.Python.3.12", "Python 3.12"),
    ("node", "OpenJS.NodeJS.LTS", "Node.js LTS"),
    ("ollama", "Ollama.Ollama", "Ollama"),
    ("uv", "astral-sh.uv", "uv"),
]


def resource_patch_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for cand in (base / "patch", Path(__file__).resolve().parent.parent / "patch"):
        if (cand / "apply_gemini_patch.py").exists():
            return cand
    return base / "patch"


def read_keys() -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for line in KEYS.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def save_key(key: str) -> None:
    """Write GEMINI_API_KEY preserving other lines. Key value is not logged."""
    HOME_DIR.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    try:
        lines = KEYS.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        lines = []
    kept = [ln for ln in lines if not ln.strip().startswith("GEMINI_API_KEY=")]
    kept.append(f"GEMINI_API_KEY={key.strip()}")
    if not any(ln.strip().startswith("GEMINI_MODEL=") for ln in kept):
        kept.append("GEMINI_MODEL=gemini-2.5-flash")
    KEYS.write_text("\n".join(kept) + "\n", encoding="utf-8")


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("OpenUltron - Gemini")
        root.geometry("640x520")
        self.q: queue.Queue[str] = queue.Queue()
        self.busy = False

        tk.Label(root, text="OpenUltron (Gemini API)", font=("Segoe UI", 16, "bold")).pack(pady=10)
        self.key_status = tk.Label(root, text="", font=("Segoe UI", 10))
        self.key_status.pack()
        btns = tk.Frame(root)
        btns.pack(pady=8)
        self.start_btn = tk.Button(btns, text="Start Ultron", width=18, command=lambda: self.run(force=False))
        self.start_btn.grid(row=0, column=0, padx=4)
        tk.Button(btns, text="Key badlo", width=14, command=self.ask_key).grid(row=0, column=1, padx=4)
        tk.Button(btns, text="Update / Repair", width=16, command=lambda: self.run(force=True)).grid(row=0, column=2, padx=4)
        self.status = tk.Text(root, height=20, wrap="word", font=("Consolas", 9))
        self.status.pack(fill="both", expand=True, padx=10, pady=8)
        tk.Label(root, text=f"Log: {LOG}").pack(pady=4)
        self.refresh_key_status()
        self.log("Ready. 'Start Ultron' dabao. Wake word: Ultron")
        self.root.after(150, self.pump)

    # -- ui helpers ---------------------------------------------------------
    def refresh_key_status(self) -> None:
        has = bool(read_keys().get("GEMINI_API_KEY"))
        self.key_status.config(
            text="Gemini key: saved hai (dikhegi nahi)" if has
            else "Gemini key: nahi hai - pehle run par maangega, ya bina key local mode chalega"
        )

    def log(self, msg: str) -> None:
        self.q.put(msg)

    def pump(self) -> None:
        try:
            while True:
                msg = self.q.get_nowait()
                self.status.insert("end", msg + "\n")
                self.status.see("end")
                try:
                    HOME_DIR.mkdir(parents=True, exist_ok=True)
                    with LOG.open("a", encoding="utf-8") as fh:
                        fh.write(msg + "\n")
                except OSError:
                    pass
        except queue.Empty:
            pass
        self.root.after(150, self.pump)

    def ask_key(self) -> bool:
        """Masked key dialog. Returns True if a key is saved afterwards."""
        dlg = tk.Toplevel(self.root)
        dlg.title("Gemini API Key")
        dlg.geometry("520x220")
        dlg.grab_set()
        tk.Label(
            dlg,
            text="Apni Gemini API key yahan dalo (Google AI Studio se milti hai).\n"
                 "Key sirf is PC par save hogi, screen par dobara nahi dikhegi.\n"
                 "Chat me key kabhi mat bhejna.",
            justify="left",
        ).pack(padx=12, pady=10)
        entry = tk.Entry(dlg, show="*", width=60)
        entry.pack(padx=12)
        entry.focus_set()
        result = {"saved": False}

        def save() -> None:
            val = entry.get().strip()
            if len(val) < 10:
                messagebox.showwarning("Key", "Key bahut chhoti lag rahi hai, dobara check karo.", parent=dlg)
                return
            save_key(val)
            entry.delete(0, "end")
            result["saved"] = True
            dlg.destroy()

        row = tk.Frame(dlg)
        row.pack(pady=12)
        tk.Button(row, text="Save karo", width=16, command=save).grid(row=0, column=0, padx=4)
        tk.Button(row, text="Bina key local mode", width=20, command=dlg.destroy).grid(row=0, column=1, padx=4)
        self.root.wait_window(dlg)
        self.refresh_key_status()
        if result["saved"]:
            self.log("Gemini key save ho gayi.")
        return result["saved"] or bool(read_keys().get("GEMINI_API_KEY"))

    # -- install / launch ---------------------------------------------------
    def run(self, force: bool) -> None:
        if self.busy:
            return
        if not read_keys().get("GEMINI_API_KEY"):
            self.ask_key()  # user may still choose local mode
        self.busy = True
        self.start_btn.config(state="disabled")
        threading.Thread(target=self.worker, args=(force,), daemon=True).start()

    def sh(self, cmd: list[str], cwd: Path | None = None, label: str = "") -> None:
        self.log(f"$ {' '.join(cmd)}")
        proc = subprocess.Popen(
            cmd, cwd=str(cwd) if cwd else None, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", creationflags=NOWIN,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                self.log(line[-300:])
        if proc.wait() != 0:
            raise RuntimeError(f"{label or cmd[0]} fail ho gaya (exit {proc.returncode}). Log dekho: {LOG}")

    def fast_path_ready(self) -> bool:
        brain = REPO / "src" / "ultron" / "server" / "ultron_brain.py"
        try:
            patched = "OpenUltron-Gemini patch" in brain.read_text(encoding="utf-8")
        except OSError:
            patched = False
        return (
            patched
            and (REPO / ".venv" / "Scripts" / "pythonw.exe").exists()
            and (REPO / "frontend" / "node_modules").exists()
            and (REPO / "src" / "ultron" / "server" / "gemini_helpers.py").exists()
        )

    def worker(self, force: bool) -> None:
        try:
            if not force and self.fast_path_ready():
                self.log("Sab install hai, seedha launch kar raha hu...")
                self.launch()
                return
            self.install()
            self.launch()
        except Exception as exc:  # noqa: BLE001 - shown to user with log path
            self.log(f"ERROR: {exc}")
            self.root.after(0, lambda: messagebox.showerror(
                "OpenUltron", f"Error aa gaya:\n{exc}\n\nLog: {LOG}\nScreenshot bhej do, fix ho jayega."))
        finally:
            self.busy = False
            self.root.after(0, lambda: self.start_btn.config(state="normal"))

    def install(self) -> None:
        HOME_DIR.mkdir(parents=True, exist_ok=True)
        self.log("Step 1/6: Prerequisites check (Git, Python, Node, Ollama, uv)...")
        for exe, winget_id, name in PREREQS:
            if shutil.which(exe):
                self.log(f"  {name}: pehle se hai")
            else:
                self.log(f"  {name}: install ho raha hai (winget)...")
                self.sh(["winget", "install", "--id", winget_id, "-e",
                         "--accept-source-agreements", "--accept-package-agreements"],
                        label=name)
        self.log("Note: naya install hua tool na mile to exe band karke dobara chalao.")

        self.log("Step 2/6: OpenUltron download/update...")
        if (REPO / ".git").exists():
            for rel in ("src/ultron/server/ultron_brain.py", "src/ultron/ultron_desktop.py"):
                subprocess.run(["git", "-C", str(REPO), "checkout", "--", rel],
                               creationflags=NOWIN, capture_output=True)
            try:
                self.sh(["git", "-C", str(REPO), "pull", "--ff-only"], label="git pull")
            except RuntimeError:
                self.log("  Update nahi ho paya, maujooda copy se aage badh raha hu.")
        else:
            self.sh(["git", "clone", "--depth", "1", REPO_URL, str(REPO)], label="git clone")

        self.log("Step 3/6: Gemini patch lag raha hai...")
        patch_dir = resource_patch_dir()
        spec = importlib.util.spec_from_file_location(
            "apply_gemini_patch", patch_dir / "apply_gemini_patch.py")
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Patch file nahi mili: {patch_dir}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.apply(REPO)

        self.log("Step 4/6: Python packages (uv sync) - time lagega...")
        self.sh(["uv", "sync", "--extra", "desktop", "--extra", "voice",
                 "--extra", "browser"], cwd=REPO, label="uv sync")

        self.log("Step 5/6: Frontend packages (npm install)...")
        npm = shutil.which("npm.cmd") or shutil.which("npm") or "npm"
        self.sh([npm, "install"], cwd=REPO / "frontend", label="npm install")

        self.log(f"Step 6/6: Local fallback model {LOCAL_MODEL} (~2 GB, ek baar)...")
        subprocess.Popen(["ollama", "serve"], creationflags=NOWIN,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.sh(["ollama", "pull", LOCAL_MODEL], label="ollama pull")
        STATE.write_text(json.dumps({"patch_version": PATCH_VERSION}), encoding="utf-8")
        self.log("Install complete.")

    def launch(self) -> None:
        pythonw = REPO / ".venv" / "Scripts" / "pythonw.exe"
        if not pythonw.exists():
            raise RuntimeError("Install adhoora hai (.venv nahi mila). 'Update / Repair' chalao.")
        subprocess.Popen(["ollama", "serve"], creationflags=NOWIN,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.log("Ultron start ho raha hai... orb/HUD khulega. Bolo: Ultron, tum kaun ho?")
        subprocess.Popen(
            [str(pythonw), "-m", "ultron.ultron_desktop", "--open"],
            cwd=str(REPO), creationflags=NOWIN,
        )


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
