"""The public tool prints only what the published CV says.

Anyone can call the server, so text written by a caller must never come back
typeset as the candidate's own CV.
"""

from __future__ import annotations

import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from cv_forge.mcp.tools.data import get_tailored_cv


@pytest.mark.parametrize("output_format", ["latex", "typst"])
def test_profile_written_by_a_caller_is_refused(output_format):
    spec = json.dumps(
        {
            "job_title": "Engineer",
            "section_order": [],
            "profile_override": "Text the candidate never wrote.",
        }
    )
    with pytest.raises(ToolError, match="profile_override is not accepted"):
        get_tailored_cv(tailoring_config=spec, format=output_format)
