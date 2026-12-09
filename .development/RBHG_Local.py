#!/usr/bin/env python3
"""Entry point for the RBHG Local desktop application."""

import os
import sys

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("--self-test", "--check-ui"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from rbhg_gui.self_test import run, check_ui
        sys.exit((run if sys.argv[1] == "--self-test" else check_ui)(sys.argv[2]))
    else:
        from rbhg_gui.window import main
        sys.exit(main())
