#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Launcher cho OTIS-PC Studio (dung cho ban chay tu source va PyInstaller)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    # --cli <lenh...>: chay bang dong lenh (vd: rom-merge, rom-merge --inspect)
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from otispc.cli import main as cli_main
        sys.exit(cli_main(sys.argv[2:]))

    from otispc.gui import main  # noqa: E402
    sys.exit(main())
