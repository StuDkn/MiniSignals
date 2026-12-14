# Double-click on Windows to open the Mini Signals ribbon without a console window.
import os, runpy, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.argv[0] = os.path.join(here, "MiniSignalsRibbon.py")
runpy.run_path(sys.argv[0], run_name="__main__")
