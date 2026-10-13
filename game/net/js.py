"""The single place that touches platform.window (web only; §B4.2).

Boundary contract: every argument passed to JS is an ASCII str, every return value is wrapped in str().
This file is also copied verbatim into game/tools/bridge_spike/ by build_spike.py, so it imports only the stdlib.
"""

import json
import platform  # pygbag's platform module in the browser (exposes platform.window)

BRIDGE_CALL_MODE = "direct"  # set to "eval" only if the §B19 step 5a spike fails in "direct" mode
CHUNK = 32768


def call(name, *args):
    sargs = [str(a) for a in args]  # never None/int/dict across the boundary
    if BRIDGE_CALL_MODE == "direct":
        return str(getattr(platform.window.BandoBridge, name)(*sargs))
    js = "BandoBridge.%s(%s)" % (name, ",".join(json.dumps(a, ensure_ascii=True) for a in sargs))
    return str(platform.window.eval(js))


def send_payload(s):
    """Return the value to pass as the payload argument (stages strings longer than CHUNK)."""
    if len(s) <= CHUNK:
        return s
    for i in range(0, len(s), CHUNK):
        call("stage", s[i:i + CHUNK])
    return "@staged"  # all staging happens inside one synchronous Python call


def read_result(rid):
    """Full result text for id rid, or None while still pending."""
    n = call("poll", rid)
    if n == "":
        return None
    text = "".join(call("part", rid, str(i)) for i in range(int(n)))
    call("release", rid)
    return text


def bridge_version():
    return str(platform.window.eval("typeof window.BandoBridge === 'object' ? window.BandoBridge.version : ''"))
