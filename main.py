import sys
from pathlib import Path

if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        from clipforge.selftest import run

        sys.exit(run(Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None))
    from clipforge.ui import main

    sys.exit(main())
