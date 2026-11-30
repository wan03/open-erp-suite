# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Classes of Meta error codes (spec section 3.4, our design)."""

CONFIGURATION = "configuration"
TEMPORARY = "temporary"
WINDOW = "window"
CONSENT = "consent"
PERMANENT = "permanent"
TEMPLATE = "template"

ERROR_CLASSES = {
    **dict.fromkeys((0, 3, 10, 190), CONFIGURATION),
    **dict.fromkeys(range(200, 300), CONFIGURATION),
    **dict.fromkeys((368, 130497, 131031), CONFIGURATION),
    **dict.fromkeys((131042, 131045, 133010), CONFIGURATION),
    **dict.fromkeys((1, 2, 131000, 131016, 133004, 131057), TEMPORARY),
    **dict.fromkeys((4, 80007, 130429, 131056), TEMPORARY),
    131047: WINDOW,
    131050: CONSENT,
    131049: PERMANENT,
    **dict.fromkeys((131026, 131021, 130403), PERMANENT),
    **dict.fromkeys((132000, 132001, 132005, 132007, 132012), TEMPLATE),
    **dict.fromkeys((132015, 132016), TEMPLATE),
    131062: PERMANENT,
    **dict.fromkeys((100, 131008, 131009, 131051, 131053), PERMANENT),
}

# R29
TEMPLATE_STATE_BY_CODE = {132015: "paused", 132016: "disabled"}

WINDOW_CLOSED_CODE = 131047
MARKETING_STOPPED_CODE = 131050

# R55: minutes to wait before retry 1, 2 and 3
RETRY_DELAYS = (1, 4, 16)


def error_class(code):
    """Class of an error code; ``None`` (timeout, connection error) is
    temporary (R53)."""
    if code is None:
        return TEMPORARY
    return ERROR_CLASSES.get(code, PERMANENT)
