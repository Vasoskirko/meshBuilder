"""Compatibility entry point; implementation lives in meshbuilder.meshing.mesh_core."""
import sys
import meshbuilder.meshing.mesh_core as implementation

if __name__ == '__main__':
    raise SystemExit(implementation.cli_main())
else:
    sys.modules[__name__] = implementation
