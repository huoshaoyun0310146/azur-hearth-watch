"""入口：python -m app [--mini]"""
import sys
from .ui import main

if __name__ == "__main__":
    main(open_mini=("--mini" in sys.argv))
