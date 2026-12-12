"""Tests for OUR patch/launcher code only, on synthetic fixture files.
The upstream OpenUltron code is not imported or executed here.
Run: python3 tests/test_gemini_patch.py
"""
import importlib.util
import py_compile
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "patch"))
import gemini_helpers as gh  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "apply_gemini_patch", ROOT / "patch" / "apply_gemini_patch.py")
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)

BRAIN_FIXTURE = '''import os
OMNIROUTE = os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128").rstrip("/")
CLOUD_MODEL = "ultron-free"
LOCAL_MODEL = os.environ.get("OMNIROUTE_LOCAL_FALLBACK", "qwen3.5:2b")

def _chat(messages, tools):
    body: dict[str, Any] = {
        "model": CLOUD_MODEL,
        "messages": messages,
        "max_tokens": 700,
        "reasoning_effort": "none",
    }
    if tools:
        body["tools"] = _tools()
    try:
        r = httpx.post(f"{OMNIROUTE}/v1/chat/completions", json=body, timeout=60)
        return r.json()
    except Exception as exc:
        logger.warning(
            "Cloud brain failed (%s); using local %s without tools", exc, LOCAL_MODEL
        )
        return _local(messages)

def _chat_stream(messages):
    body = {
        "model": CLOUD_MODEL,
        "messages": messages,
        "max_tokens": 700,
        "reasoning_effort": "none",
        "stream": True,
        "tools": _tools(),
    }
    try:
        with httpx.stream(
            "POST", f"{OMNIROUTE}/v1/chat/completions", json=body, timeout=60
        ) as r:
            yield r
    except Exception as exc:
        logger.warning(
            "Cloud brain stream failed (%s); using local %s without tools",
            exc, LOCAL_MODEL,
        )
'''

DESKTOP_FIXTURE = '''def ensure_services():
    out = open(HOME_DIR / "desktop-services.log", "ab")
    if not _port_open(20128):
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
        )
    port = _api_port()
    for _ in range(180):
        if _port_open(20128) and _port_open(port):
            return
'''


def main() -> None:
    # 1. compile our files
    for f in ("launcher/OpenUltron-Gemini.py", "patch/apply_gemini_patch.py",
              "patch/gemini_helpers.py"):
        py_compile.compile(str(ROOT / f), doraise=True)
    print("PASS compile launcher+patch+helpers")

    # 2. gemini config / request building (fake key, no network)
    assert gh.gemini_config({}) is None
    assert gh.gemini_config({"GEMINI_API_KEY": "  "}) is None
    key, model = gh.gemini_config({"GEMINI_API_KEY": "FAKE-KEY-FOR-TEST"})
    assert model == "gemini-2.5-flash", model
    key2, model2 = gh.gemini_config(
        {"GEMINI_API_KEY": "FAKE", "GEMINI_MODEL": "gemini-2.5-pro"})
    assert model2 == "gemini-2.5-pro"
    assert gh.GEMINI_URL == (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
    headers = gh.gemini_headers(key)
    assert headers["Authorization"] == "Bearer FAKE-KEY-FOR-TEST"
    body = gh.build_gemini_body(model, [{"role": "user", "content": "hi"}],
                                tools=[{"type": "function"}], stream=True)
    assert body["model"] == "gemini-2.5-flash" and body["stream"] is True
    assert "tools" in body and "reasoning_effort" not in body
    print("PASS gemini config + request building (mock, no network)")

    # 3. patcher on synthetic fixture + idempotency + syntax of result
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td)
        brain = repo / "src/ultron/server/ultron_brain.py"
        desktop = repo / "src/ultron/ultron_desktop.py"
        brain.parent.mkdir(parents=True)
        brain.write_text(BRAIN_FIXTURE)
        desktop.write_text(DESKTOP_FIXTURE)
        patcher.apply(repo)
        b, d = brain.read_text(), desktop.read_text()
        assert "gemini_config" in b and "GEMINI_URL" in b
        assert "Gemini API key nahi mili" in b and "_local(messages)" in b
        assert "reasoning_effort" not in b
        assert 'f"{OMNIROUTE}/v1/chat/completions"' not in b
        assert "omni.exists()" in d and "omni_started" in d
        assert "if _port_open(20128) and _port_open(port):" not in d
        assert (repo / "src/ultron/server/gemini_helpers.py").exists()
        assert brain.with_suffix(".py.bak-gemini").exists()
        py_compile.compile(str(brain), doraise=True)
        py_compile.compile(str(desktop), doraise=True)
        patcher.apply(repo)  # second run: already patched, no error, no dup
        assert brain.read_text().count("OpenUltron-Gemini patch") == 1
    print("PASS patcher fixture transform + idempotent + result compiles")

    # 4. workflow YAML parses and has the required build shape
    try:
        import yaml
    except ImportError:
        print("SKIP yaml parse (pyyaml not installed)")
    else:
        wf = yaml.safe_load((ROOT / ".github/workflows/build-exe.yml").read_text())
        steps = wf["jobs"]["build"]["steps"]
        text = (ROOT / ".github/workflows/build-exe.yml").read_text()
        assert wf["jobs"]["build"]["runs-on"] == "windows-latest"
        assert "OpenUltron-Gemini" in text and "--onefile" in text
        assert "--windowed" in text and "patch;patch" in text
        assert len(steps) >= 6
        print("PASS workflow YAML parse + windows/onefile/windowed/add-data")

    # 5. no secret-looking strings in our deliverables
    for f in ROOT.rglob("*"):
        if f.is_file() and "repo" not in f.parts and "tests" not in f.parts and f.suffix in (".py", ".yml", ".txt"):
            t = f.read_text(encoding="utf-8", errors="ignore")
            assert "AIza" not in t, f
    print("PASS no embedded key material")
    print("ALL TESTS DONE")


if __name__ == "__main__":
    main()
