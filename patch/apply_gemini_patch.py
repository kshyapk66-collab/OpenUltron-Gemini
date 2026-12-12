"""Apply the Gemini patch to a local OpenUltron clone (textual, idempotent).

Usage: python apply_gemini_patch.py <path-to-OpenUltron-clone>
- Copies gemini_helpers.py into src/ultron/server/
- Patches ultron_brain.py: Gemini first (when GEMINI_API_KEY is set),
  otherwise a clear Hinglish log line + local Ollama fallback.
- Patches ultron_desktop.py ensure_services(): OmniRoute is started only
  when omniroute.cmd actually exists, and the boot wait no longer blocks
  on port 20128 in Gemini/local mode.
Backups (.bak-gemini) are written once. Fails loudly if an anchor is missing
(upstream changed) instead of silently half-patching.
No API key is read, written, or logged by this script.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

MARKER = "# OpenUltron-Gemini patch"

BRAIN_IMPORT_ANCHOR = 'LOCAL_MODEL = os.environ.get("OMNIROUTE_LOCAL_FALLBACK", "qwen3.5:2b")'
BRAIN_IMPORT_NEW = BRAIN_IMPORT_ANCHOR + f"""

{MARKER}: Gemini is the cloud brain when GEMINI_API_KEY is set in
# ~/.openjarvis/cloud-keys.env (entered by the user; never logged).
from ultron.server.gemini_helpers import GEMINI_URL, gemini_config, gemini_headers"""

CHAT_OLD = '''    body: dict[str, Any] = {
        "model": CLOUD_MODEL,
        "messages": messages,
        "max_tokens": 700,
        "reasoning_effort": "none",
    }
    if tools:
        body["tools"] = _tools()
    try:
        r = httpx.post(f"{OMNIROUTE}/v1/chat/completions", json=body, timeout=60)'''
CHAT_NEW = '''    cfg = gemini_config()
    if cfg is None:
        logger.warning(
            "Gemini API key nahi mili (cloud-keys.env me GEMINI_API_KEY dalo); "
            "local model %s use kar raha hu",
            LOCAL_MODEL,
        )
        return _local(messages)
    _gemini_key, _gemini_model = cfg
    body: dict[str, Any] = {
        "model": _gemini_model,
        "messages": messages,
        "max_tokens": 700,
    }
    if tools:
        body["tools"] = _tools()
    try:
        r = httpx.post(
            GEMINI_URL, json=body, headers=gemini_headers(_gemini_key), timeout=60
        )'''
CHAT_FAIL_OLD = '"Cloud brain failed (%s); using local %s without tools", exc, LOCAL_MODEL'
CHAT_FAIL_NEW = (
    '"Gemini fail ho gaya (%s); local model %s use kar raha hu bina tools ke", '
    "exc, LOCAL_MODEL"
)

STREAM_OLD = '''    body = {
        "model": CLOUD_MODEL,
        "messages": messages,
        "max_tokens": 700,
        "reasoning_effort": "none",
        "stream": True,
        "tools": _tools(),
    }'''
STREAM_NEW = '''    cfg = gemini_config()
    if cfg is None:
        logger.warning(
            "Gemini API key nahi mili (cloud-keys.env me GEMINI_API_KEY dalo); "
            "local model %s use kar raha hu",
            LOCAL_MODEL,
        )
        msg = _local(messages)
        if msg.get("content"):
            yield msg["content"]
        return msg
    _gemini_key, _gemini_model = cfg
    body = {
        "model": _gemini_model,
        "messages": messages,
        "max_tokens": 700,
        "stream": True,
        "tools": _tools(),
    }'''
STREAM_CALL_OLD = '''        with httpx.stream(
            "POST", f"{OMNIROUTE}/v1/chat/completions", json=body, timeout=60
        ) as r:'''
STREAM_CALL_NEW = '''        with httpx.stream(
            "POST",
            GEMINI_URL,
            json=body,
            headers=gemini_headers(_gemini_key),
            timeout=60,
        ) as r:'''
STREAM_FAIL_OLD = '"Cloud brain stream failed (%s); using local %s without tools",'
STREAM_FAIL_NEW = '"Gemini stream fail ho gaya (%s); local model %s use kar raha hu",'

DESKTOP_OLD = '''    if not _port_open(20128):
        omni = Path(os.environ.get("APPDATA", "")) / "npm" / "omniroute.cmd"
        log.info("Starting OmniRoute")
        _CHILDREN.append(
            subprocess.Popen(
                [str(omni), "--no-open"],  # nosemgrep
                cwd=Path.home(),
                stdout=out,
                stderr=out,
                creationflags=NOWIN,
            )
        )'''
DESKTOP_NEW = '''    # OpenUltron-Gemini patch: OmniRoute is optional. Start it only when it
    # is actually installed; in Gemini/local mode boot must not wait on 20128.
    omni = Path(os.environ.get("APPDATA", "")) / "npm" / "omniroute.cmd"
    omni_started = False
    if not _port_open(20128) and omni.exists():
        log.info("Starting OmniRoute")
        _CHILDREN.append(
            subprocess.Popen(
                [str(omni), "--no-open"],  # nosemgrep
                cwd=Path.home(),
                stdout=out,
                stderr=out,
                creationflags=NOWIN,
            )
        )
        omni_started = True
    elif not omni.exists():
        log.info("OmniRoute nahi mila, Gemini/local mode me aage badh raha hu")'''
WAIT_OLD = "        if _port_open(20128) and _port_open(port):"
WAIT_NEW = "        if _port_open(port) and (not omni_started or _port_open(20128)):"


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(
            f"PATCH FAIL ({label}): anchor {count} baar mila, 1 chahiye tha. "
            "Upstream code badal gaya hoga; patch update karna padega."
        )
    return text.replace(old, new, 1)


def _patch_file(path: Path, pairs: list[tuple[str, str, str]]) -> bool:
    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        print(f"already patched: {path.name}")
        return False
    for old, new, label in pairs:
        text = _replace_once(text, old, new, label)
    backup = path.with_suffix(path.suffix + ".bak-gemini")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_text(text, encoding="utf-8")
    print(f"patched: {path}")
    return True


def apply(repo: Path) -> None:
    brain = repo / "src" / "ultron" / "server" / "ultron_brain.py"
    desktop = repo / "src" / "ultron" / "ultron_desktop.py"
    for f in (brain, desktop):
        if not f.exists():
            raise SystemExit(f"PATCH FAIL: file nahi mili: {f}")
    helpers_src = Path(__file__).resolve().parent / "gemini_helpers.py"
    helpers_dst = repo / "src" / "ultron" / "server" / "gemini_helpers.py"
    shutil.copy2(helpers_src, helpers_dst)
    print(f"copied: {helpers_dst}")
    _patch_file(
        brain,
        [
            (BRAIN_IMPORT_ANCHOR, BRAIN_IMPORT_NEW, "brain import"),
            (CHAT_OLD, CHAT_NEW, "brain _chat"),
            (CHAT_FAIL_OLD, CHAT_FAIL_NEW, "brain _chat fail msg"),
            (STREAM_OLD, STREAM_NEW, "brain _chat_stream"),
            (STREAM_CALL_OLD, STREAM_CALL_NEW, "brain stream call"),
            (STREAM_FAIL_OLD, STREAM_FAIL_NEW, "brain stream fail msg"),
        ],
    )
    _patch_file(
        desktop,
        [
            (DESKTOP_OLD, DESKTOP_NEW, "desktop ensure_services"),
            (WAIT_OLD, WAIT_NEW, "desktop boot wait"),
        ],
    )
    print("Gemini patch complete.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python apply_gemini_patch.py <OpenUltron-clone-path>")
    apply(Path(sys.argv[1]).expanduser())
