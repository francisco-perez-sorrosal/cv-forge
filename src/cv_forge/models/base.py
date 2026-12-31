"""What the models of the CV data share."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

# The id of an entry, `<type>-<slug>`: the overlay, the two-page spec and other
# entries name it by this.
EntryId = str


class CvModel(BaseModel):
    """Takes a field by its name here, or by its name in the JSON Resume schema."""

    model_config = ConfigDict(populate_by_name=True)
