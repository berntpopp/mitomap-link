"""The one data release this application build serves (bumped by a reviewed PR).

Must equal ``container-release.json`` ``data.release_tag``/``data.digest``
(``tests/unit/test_release_contract.py`` enforces it).
"""

RELEASE_TAG = "data-mitomap-70ddb0241ade83c9"
COMPRESSED_SHA256 = "0f2069e00556861a7fb0d6b9c0f7754a2e5c3b909267d15072a83581af967954"
EXPANDED_SHA256 = "70ddb0241ade83c9052086f3f88a72b245d7f60b2ab651e019afa73a31f5ce50"
# When the data-release run downloaded the MITOMAP dump (RFC 3339 UTC); served as
# `_meta.retrieved_at`. The snapshot itself holds no wall-clock value, so bump this with the pin.
# ponytail: a development `LOCAL_DATABASE` override reports this time too; store it in the
# snapshot meta if overrides ever serve real data.
RETRIEVED_AT = "2026-12-28T14:58:24Z"
BUNDLE_URL = (
    f"https://github.com/berntpopp/mitomap-link/releases/download/{RELEASE_TAG}/mitomap.sqlite.gz"
)
