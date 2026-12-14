import sys
from pathlib import Path

# Ensure src directory is in python path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from arnold.main import main

if __name__ == "__main__":
    main()


