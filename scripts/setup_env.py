"""Buat .env dari .env.example: tanya password & folder repo, isi APP_SECRET acak. Dilewati bila .env sudah ada."""
import re
import secrets
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
env = root / ".env"


def fill(text: str, values: dict) -> str:
    for k, v in values.items():
        text = re.sub(rf"^{k}=.*$", lambda _: f"{k}={v}", text, flags=re.M)
    return text


if __name__ == "__main__":
    if env.exists():
        print(".env sudah ada, dilewati.")
        sys.exit(0)
    pw = ""
    while not pw.strip():
        pw = input("Buat password login web (dibagikan ke tim QA): ").strip()
    home = Path.home() / "git"
    roots = input(f"Folder induk repo Git [{home}] (Enter = default): ").strip() or str(home)
    env.write_text(
        fill((root / ".env.example").read_text(encoding="utf-8"),
             {"APP_PASSWORD": pw, "APP_SECRET": secrets.token_hex(32), "GIT_ROOTS": roots}),
        encoding="utf-8",
    )
    print(".env dibuat.")
