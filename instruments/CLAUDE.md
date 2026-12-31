**Patreon validation:** After an instrument rental request is submitted, `instruments/patreon.py` paginates the Patreon API v2 campaign member list to check whether the submitter's email has an active Patreon pledge. The result is stored on `InstrumentRentalRequestSubmission.patreon_validated` (None = not checked, True = active, False = not found / inactive) and included in the manager notification email. Requires in `local.py`:
- `PATREON_ACCESS_TOKEN` — creator access token (must have `campaigns.members` and `campaigns.members[email]` scopes)
- `PATREON_CAMPAIGN_ID` — numeric campaign ID

If either setting is absent the check is skipped silently (field stays None).
