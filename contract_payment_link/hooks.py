# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def uninstall_hook(env):
    """Without this module a queued link attempt would charge the saved
    payment method instead: cancel the link attempts still waiting to run."""
    attempts = env["contract.charge.attempt"].search(
        [("charge_mode", "=", "link"), ("outcome", "=", "queued")]
    )
    attempts.write({"outcome": "cancelled"})
