"""How a reader gets in touch, without an email address or a phone number.

Neither is printed in any format, and neither needs to be in the data.
"""

from __future__ import annotations

from cv_forge.models.resume import PersonalInfo

# Printed wherever a contact detail would be.
CONTACT_STAND_IN = "Ask me"
# The profile a reader is sent to.
_CONTACT_NETWORK = "LinkedIn"


def contact_link(info: PersonalInfo) -> str:
    """Address of the profile a reader can write to, or '' when the data has none."""
    return info.address_of(_CONTACT_NETWORK)
