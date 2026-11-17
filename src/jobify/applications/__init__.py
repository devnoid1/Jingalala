"""Applications: the Kanban board (applied, interview, offer, rejected, ghosted).

  router.py   GET/POST /applications, PATCH/DELETE /applications/{id}
  service.py  card CRUD, stage moves, notes, interview events and offer fields (stored as JSON: the UI replaces them
              wholesale), and sweep_ghosted (no inbound mail for 30 days -> ghosted; run daily by src/workers)

Cards are created from Jobs ("Mark applied") or by hand, and moved forward by matched email (mail/). Every query is
scoped to the caller.
"""
