import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def launch():
    from core import ROOT
    from core.application import GhaziXApplication
    for name in ("homepage/index.html", "homepage/animation.js", "styles/dark_theme.qss",
                 "core/rules.json", "assets/icons/GhaziX.ico"):
        if not (ROOT / name).is_file():
            raise FileNotFoundError(name)
    if sys.argv[1:] in (["--verify-release"], ["--verify-start"]):
        from core.diagnostics import verify
        with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            app = GhaziXApplication(test_directory=Path(tmp))
            return verify(app, Path(tmp), "--verify-release" in sys.argv)
    app = GhaziXApplication()
    app.start()
    return app.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(launch())
    except Exception as error:
        if not getattr(sys, "frozen", False):
            raise
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,
            f"GhaziX could not start ({type(error).__name__}). Check that the entire folder "
            "was extracted, that your local app data is writable and that no other copy is open. "
            "Reinstall if files are missing.", "GhaziX Browser", 16)
        raise SystemExit(1)
