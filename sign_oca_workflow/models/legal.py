# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The legal choices L1-L4 (specs/sign_oca_workflow.md R106): options, labels and
the sources shown with each option. Labels and sources are translatable; their
Spanish text is the one the spec gives."""

AGREEMENT_BASIS = [
    ("in_flow", "The signer's acceptance on the signing page"),
    ("prior_agreement", "A prior agreement recorded with each contact, as well"),
]
TECHNICAL_DATA = [
    ("ip_browser", "IP address and browser"),
    (
        "ip_browser_location",
        "IP address, browser and location if the signer allows it",
    ),
]
CERTIFICATE_PARTY_DATA = [
    ("full", "Complete: e-mail, IP address, browser and location"),
    ("masked", "Masked: part of the e-mail and of the IP address"),
]
RETENTION = [
    ("10", "10 years"),
    ("custom", "Another period, under the rule your adviser names"),
]


def sources(env):
    """R106: the sources shown under each option, in the language of `env`."""
    return {
        "agreement_basis": {
            "in_flow": env._(
                "Law 126-02 arts. 13 and 14; Decree 335-03 art. 87.2; INDOTEL "
                "Resolution 067-2025 art. 8"
            ),
            "prior_agreement": env._(
                "Decree 335-03 art. 1, numeral 17 («by agreement between the "
                "parties»); Law 126-02 art. 17 (procedure agreed beforehand)"
            ),
        },
        "technical_data": {
            "ip_browser": env._(
                "Law 172-13 arts. 5.2 and 5.8 (adequate, not excessive data)"
            ),
            "ip_browser_location": env._(
                "Law 126-02 art. 10 (identification of the author and reliability); "
                "Law 172-13 arts. 5.3, 5.4 and 27.4"
            ),
        },
        "certificate_party_data": {
            "full": env._(
                "Law 126-02 arts. 10 and 11 (identification, origin and destination); "
                "Law 172-13 arts. 4.4 and 27.4"
            ),
            "masked": env._(
                "Law 172-13 arts. 5.8 (data not excessive) and 28 (disclosure to third "
                "parties)"
            ),
        },
        "retention": {
            "10": env._(
                "Law 11-92 art. 50, letter h (documents of the taxpayer's operations); "
                "Decree 335-03 art. 88.1"
            ),
            "custom": env._(
                "Decree 335-03 arts. 88.1 and 88.3 (the period is set by the rules of "
                "each subject); Law 172-13 arts. 8 and 15"
            ),
        },
    }


def effects(env):
    """R106: the effect of each option, in the language of `env`."""
    return {
        "agreement_basis": {
            "in_flow": env._(
                "The consent step on the signing page is the agreement. Nothing more "
                "is required."
            ),
            "prior_agreement": env._(
                "Sending needs a recorded prior agreement with each external signer's "
                "company or person; the consent step stays."
            ),
        },
        "technical_data": {
            "ip_browser": env._(
                "The signer's location is never asked; the IP address and the browser "
                "are kept."
            ),
            "ip_browser_location": env._(
                "The location is asked when the request asks for it and the signer's "
                "browser allows it."
            ),
        },
        "certificate_party_data": {
            "full": env._(
                "The certificate sent to signers shows every signer's e-mail, IP "
                "address, browser and location."
            ),
            "masked": env._(
                "The certificate sent to signers masks the other signers' e-mail "
                "and IP address and leaves out their browser and location."
            ),
        },
        "retention": {
            "10": env._("Requests and their evidence are kept for 10 years."),
            "custom": env._(
                "Requests and their evidence are kept for the years entered."
            ),
        },
    }


SETTINGS = {
    "agreement_basis": ("sign_workflow_agreement_basis", AGREEMENT_BASIS),
    "technical_data": ("sign_workflow_technical_data", TECHNICAL_DATA),
    "certificate_party_data": (
        "sign_workflow_certificate_party_data",
        CERTIFICATE_PARTY_DATA,
    ),
    "retention": ("sign_workflow_retention", RETENTION),
}


def advice(env):
    """R106: the help under the legal choices."""
    return env._(
        "Choose following your legal adviser. The application does not decide for you "
        "and keeps who chose and when."
    )
