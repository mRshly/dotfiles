import base64
import sys
from datetime import datetime

APP = "dotfiles-review"


class Progress:
    def __init__(self, output=None):
        self._output = output or sys.stderr
        self._terminal = self._output.isatty()

    def stage(self, message):
        self._line(message)
        self._report("working", message)

    def reads(self, count):
        if self._terminal:
            message = f"レビューしています (読み取り {count} 回)"
            self._output.write(f"\r\x1b[K{datetime.now():%H:%M:%S} {message}")
            self._report("working", message)

    def finish(self, state, message):
        if self._terminal:
            self._output.write("\n")
        self._line(message)
        self._report(state, message)

    def _line(self, message):
        print(f"{datetime.now():%H:%M:%S} {message}", file=self._output, flush=True)

    def _report(self, state, message):
        """Program Status Protocol (OSC 7501), which terminals that do not know it ignore."""
        if self._terminal:
            encoded = base64.b64encode(message.encode()).decode()
            self._output.write(f"\x1b]7501;state={state}:app={APP}:msg={encoded}\x1b\\")
            self._output.flush()
