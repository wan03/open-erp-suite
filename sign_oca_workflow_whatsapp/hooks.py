# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def uninstall_hook(env):
    """Without the bridge, nothing new may ask for a code by WhatsApp: company
    defaults and signers of requests not sent yet go back to e-mail. Signers of
    requests already sent keep their channel, which then reports that it is not
    installed (R49), so that no change escapes the evidence record."""
    env["res.company"].with_context(active_test=False).search(
        [("sign_workflow_otp_channel", "=", "whatsapp")]
    ).write({"sign_workflow_otp_channel": "email"})
    env.cr.execute(
        """
        UPDATE sign_oca_request_signer AS signer
           SET otp_channel = 'email'
          FROM sign_oca_request AS request
         WHERE signer.request_id = request.id
           AND request.state = '1_draft'
           AND signer.otp_channel = 'whatsapp'
        """
    )
