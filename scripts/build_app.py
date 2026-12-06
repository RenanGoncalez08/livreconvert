"""Gera o app de desktop com PyInstaller: dist/LivreConvert/."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    # Windows tem limite de caminho (MAX_PATH): em pastas profundas use --out C:/lcb
    out_root = Path(sys.argv[sys.argv.index("--out") + 1]).resolve() if "--out" in sys.argv else ROOT
    spec = ROOT / "packaging" / "livreconvert.spec"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--distpath", str(out_root / "dist"), "--workpath", str(out_root / "build"), str(spec)]
    code = subprocess.call(cmd, cwd=ROOT)
    if code != 0:
        print("Falha no build.", file=sys.stderr)
        return code
    out = out_root / "dist" / "LivreConvert"
    print(f"App gerado em: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
