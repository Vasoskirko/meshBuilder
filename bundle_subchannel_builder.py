"""Compatibility entry point; implementation lives in meshbuilder.bundle.bundle_subchannel_builder."""
import sys
import meshbuilder.bundle.bundle_subchannel_builder as implementation

if __name__ == '__main__':
    raise SystemExit(implementation.main())
else:
    sys.modules[__name__] = implementation
