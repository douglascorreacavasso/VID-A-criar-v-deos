# VID&A (16/11, doug): dois cliques abre o programa sem janela preta.
import os, runpy, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.argv = ["vida.py"] + sys.argv[1:]
runpy.run_path("vida.py", run_name="__main__")
