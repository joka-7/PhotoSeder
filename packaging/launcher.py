"""Entry point frozen into the Windows executable."""

import multiprocessing
import sys

from photoseder.launcher import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
