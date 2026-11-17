"""Mail: how email reaches Jobify and how users send it. Nothing is ever sent without a click.

  inbox.py, inbox_router.py      every user's job-hunt address (name.xxxx@INBOX_DOMAIN): Cloudflare Email Routing ->
                                 a Worker -> POST /api/inbound/email (HMAC-signed); read, reply (user-clicked only)
  gmail_sync.py, gmail_router.py Gmail read-only sync (gmail.readonly; a restricted Google scope) via the OAuth
                                 callback; only messages matching the user's own applications are stored
  gmail_send.py                  "send from my Gmail" (gmail.send only, a separate connection), explicit confirm,
                                 daily limit, Reply-To = the user's Jobify address tagged with the application
  ingest.py                      the shared path both inboxes use: classify, match to an application, move it
                                 FORWARD only (unauthenticated senders never move cards)
"""
