"""Compatibility entry point; implementation lives in meshbuilder.ui.mesh_gui."""
import sys
import meshbuilder.ui.mesh_gui as implementation

if __name__ == '__main__':
    raise SystemExit(implementation.main())
else:
    sys.modules[__name__] = implementation
