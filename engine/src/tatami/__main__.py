"""Runs the command line for `python -m tatami` and the bundled tatami-engine.exe."""

from tatami.cli import app

if __name__ == "__main__":
    app(prog_name="tatami")
