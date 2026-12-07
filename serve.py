"""Start the app without Docker: python serve.py

Reads settings from a .env file beside this file (see .env.example), brings the
database up to date, gathers the static files, then serves with Waitress, a
small production web server that runs on Windows, macOS and Linux.
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_env_file(path):
    """KEY=value lines. Values already set in the real environment win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main():
    load_env_file(BASE_DIR / ".env")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.settings")
    # When started in the background (pythonw, a scheduled task) there is no
    # terminal to print to, so send everything to a file instead.
    if os.environ.get("LOG_FILE"):
        sys.stdout = sys.stderr = open(os.environ["LOG_FILE"], "a", buffering=1, encoding="utf-8")
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")  # only this computer; a proxy in front does the rest
    if not 1 <= port <= 65535:
        raise SystemExit("Invalid PORT")

    import django
    from django.core.management import call_command

    django.setup()
    call_command("migrate", interactive=False, verbosity=1)
    call_command("collectstatic", interactive=False, verbosity=0)

    from waitress import serve

    from app.wsgi import application

    print(f"Policy Lab is running at http://{host}:{port}/  (Ctrl+C to stop)", flush=True)
    serve(application, host=host, port=port, threads=8, ident="policylab")


if __name__ == "__main__":
    sys.exit(main())
