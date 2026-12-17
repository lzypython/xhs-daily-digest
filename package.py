"""Build an installable ZIP from reviewed sources, never from the runtime home."""
from pathlib import Path
import re
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = "xhs-daily-digest"
SKILL = ROOT / "skills" / NAME
FILES = (
    "SKILL.md", "agents/openai.yaml",
    "references/browser.md", "references/display.md", "references/queue.md",
    "references/setup.md", "references/tools.md", "references/vision.md",
    "scripts/digest.py", "scripts/notion_template.py", "scripts/presentation.py",
    "tests/test_digest.py", "tests/test_install.py",
)
PRIVATE = re.compile(
    r"(?i)(?:/(?:Users|home)/[^/\s]+/|[a-z]:\\Users\\[^\\]+\\|"
    r"\b[a-f0-9]{24,}\b|\b[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}\b|"
    r"(?:xsec_token|web_session)=[a-z0-9_=-]{8,}|"
    r"\b(?:ntn_|secret_|sk-)[a-z0-9_-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


def build():
    dest = ROOT / "dist"
    dest.mkdir(exist_ok=True)
    out = dest / (NAME + ".zip")
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        path = Path(tmp) / out.name
        with zipfile.ZipFile(path, "w") as archive:
            for rel in (*FILES, "LICENSE"):
                src = ROOT / rel if rel == "LICENSE" else SKILL / rel
                if src.resolve() != src or not src.is_file():
                    raise ValueError(f"Missing or redirected source: {rel}")
                raw = src.read_bytes()
                if PRIVATE.search(raw.decode("utf-8")):
                    raise ValueError(f"Check for private data: {rel}")
                info = zipfile.ZipInfo(f"{NAME}/{rel}")
                info.external_attr = 0o100644 << 16
                archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError("Archive failed integrity check")
        path.replace(out)
    return out


if __name__ == "__main__":
    print(build())
