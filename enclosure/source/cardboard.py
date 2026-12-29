"""Generate and check the two tab-and-slot sheets and the on-screen guide."""

import sys
from runpy import run_path
from shutil import copyfile

from layout import ROOT

if __name__ == "__main__":
    kit = ROOT / "two-feet"
    sys.path.insert(0, str(kit / "source"))
    for script in ("template.py", "verify_print.py", "guide.py"):
        run_path(str(kit / "source" / script))
    copyfile(kit / "EX30-cardboard.pdf", ROOT / "EX30-cardboard.pdf")
