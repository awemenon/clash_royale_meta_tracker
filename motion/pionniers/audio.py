"""Bande-son des « Pionniers de la saison » : celle du « Top 10 du jour » (même plateau, même voix), voir motion/top10/audio.py."""
import os, runpy, sys
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "top10", "audio.py"), run_name="__main__")
