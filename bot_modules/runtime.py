"""Runtime context registry so site modules share the chrome_tixcraft facade state."""

_context = None


def register_context(module):
    global _context
    _context = module


def get_context():
    if _context is None:
        raise RuntimeError("Bot runtime context has not been registered yet.")
    return _context
