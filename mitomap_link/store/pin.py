"""The one data release this application build serves (bumped by a reviewed PR).

Must equal ``container-release.json`` ``data.release_tag``/``data.digest``
(``tests/unit/test_release_contract.py`` enforces it).
"""

RELEASE_TAG = "data-mitomap-60fdba6c9b8fa9e9"
COMPRESSED_SHA256 = "925372ae280a2c6f8020719ad15741096aa467f39407198c52376f613337dc07"
EXPANDED_SHA256 = "60fdba6c9b8fa9e9672908aa4c6fc37c34e2810ee73368552a330f0506a4536e"
# When the data-release run downloaded the MITOMAP dump (RFC 3339 UTC); served as
# `_meta.retrieved_at`. The snapshot itself holds no wall-clock value, so bump this with the pin.
# ponytail: a development `LOCAL_DATABASE` override reports this time too; store it in the
# snapshot meta if overrides ever serve real data.
RETRIEVED_AT = "2026-12-03T02:54:54Z"
BUNDLE_URL = (
    f"https://github.com/berntpopp/mitomap-link/releases/download/{RELEASE_TAG}/mitomap.sqlite.gz"
)
