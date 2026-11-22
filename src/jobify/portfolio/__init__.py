"""Portfolio: a user's public portfolio page.

  router.py   GET/PUT /portfolio, publish/unpublish, username availability, regenerate, and the public
              GET /portfolio/{username} (published snapshot only; declared after the static paths)
  service.py  lenient drafts (autosave never drops edits), strict publish (name required, http(s) links only) that
              snapshots into published_content, and a deterministic regenerate that only fills empty fields
"""
