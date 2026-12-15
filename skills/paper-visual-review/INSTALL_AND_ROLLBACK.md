# Candidate installation and rollback

Do not install this candidate over the current global `paper-visual-review` until the local samples have been accepted.

## Safe evaluation

1. Extract the candidate ZIP into a new temporary directory.
2. Verify that the archive contains one `paper-visual-review/` root and does not contain PDFs, generated reports, caches, `__pycache__`, or `.pyc` files.
3. Run `python paper-visual-review/scripts/paper_review.py --help` and the synthetic demo in a new output directory.
4. Point an isolated Codex Skill location at this directory, or install under a distinct name such as `paper-visual-review-v4-candidate`; do not overwrite the V3 directory.

## Promotion after acceptance

1. Record the current installed Skill path and archive its complete directory.
2. Copy the candidate into a new versioned directory.
3. Switch the Skill registration to the new directory only after tests pass in that location.
4. Keep the archived V3 directory and existing reading outputs unchanged.

## Rollback

Switch the Skill registration back to the archived V3 directory. Reports and caches are versioned by profile/job fingerprint, so rollback must not delete existing V4 candidate jobs or rewrite older V3 outputs. Remove the candidate directory only after verifying the registration no longer points to it.
