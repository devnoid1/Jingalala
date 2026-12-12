"""List every field of an application form, run inside the page.

The script stamps each control (or each radio/checkbox group) with ``data-jg-ref`` so the filler
can find it again, and returns its label, kind, required flag and options. Labels come from, in
order: ``<label for>``, a wrapping ``<label>``, ``aria-labelledby``, ``aria-label``, the group's
``<legend>``, the nearest preceding label-like element in the field's container, the placeholder,
then the control's name. A trailing ``*`` (Lever: ``✱``) marks the field required and is removed.

Dropdowns drawn as a button that opens a list (``aria-haspopup="listbox"``, Workday's every select)
are kind ``listbox``; their options exist only once opened, so ``listbox_options`` opens each one,
reads ``[role=option]`` and closes it again (a click, never a write).
"""

from .fields import FormField

READ_SCRIPT = r"""
(rootSelector) => {
  const root = document.querySelector(rootSelector) || document.body;
  const clean = (t) => (t || "").replace(/\s+/g, " ").trim();
  const visible = (el) => {
    if (el.type === "file") return true;                 // file inputs are often hidden behind a button
    const s = getComputedStyle(el);
    return s.display !== "none" && s.visibility !== "hidden" && el.getClientRects().length > 0;
  };
  const textOf = (el) => clean(el ? el.innerText || el.textContent : "");
  const ownLabel = (el) => {
    if (el.id) {
      const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (l && textOf(l)) return textOf(l);
    }
    const wrap = el.closest("label");
    if (wrap) {
      const copy = wrap.cloneNode(true);
      copy.querySelectorAll("input,select,textarea,option").forEach((n) => n.remove());
      if (textOf(copy)) return textOf(copy);
    }
    const by = el.getAttribute("aria-labelledby");
    if (by) {
      const t = by.split(/\s+/).map((id) => textOf(document.getElementById(id))).join(" ");
      if (clean(t)) return clean(t);
    }
    return clean(el.getAttribute("aria-label"));
  };
  const groupLabel = (el) => {
    const fs = el.closest("fieldset");
    if (fs) { const lg = fs.querySelector("legend"); if (lg && textOf(lg)) return textOf(lg); }
    const by = el.closest("[role=radiogroup],[role=group]");
    if (by) { const l = ownLabel(by); if (l) return l; }
    let box = el.parentElement;
    for (let i = 0; box && i < 5; i++, box = box.parentElement) {
      const l = box.querySelector(":scope > label, :scope > .application-label, :scope > [class*='label'], :scope > legend, :scope > div > label");
      // never another control's label: one pointing elsewhere with for=, or one wrapping another control
      const others = l && ((l.htmlFor && l.htmlFor !== el.id) || l.querySelector("input,select,textarea,button"));
      if (l && !l.contains(el) && !others && textOf(l)) return textOf(l);
    }
    return "";
  };
  const kindOf = (el) => {
    const tag = el.tagName.toLowerCase();
    if (tag === "select") return "select";
    if (tag === "textarea") return "textarea";
    if (el.autocomplete === "tel" || el.classList.contains("iti__tel-input")) return "tel";
    if (el.getAttribute("role") === "combobox") return "combobox";
    const t = (el.type || "text").toLowerCase();
    if (["text","email","tel","url","number","date","radio","checkbox","file"].includes(t)) return t;
    if (t === "search") return "text";
    return "unknown";
  };
  const out = []; const groups = new Map(); let n = 0;
  const controls = root.querySelectorAll("input, select, textarea");
  for (const el of controls) {
    const t = (el.type || "").toLowerCase();
    if (["hidden","submit","button","reset","image"].includes(t)) continue;
    if (el.disabled || el.getAttribute("aria-hidden") === "true" || !visible(el)) continue;
    if (el.closest(".ashby-application-form-autofill-uploader, .iti__dropdown-content")) continue;
    const kind = kindOf(el);
    const wrapper = el.closest(".ashby-application-form-field-entry, .field-wrapper");
    const required = el.required || el.getAttribute("aria-required") === "true" ||
      !!wrapper?.querySelector('input[aria-hidden="true"][required], label[class*="required"]');
    if (kind === "radio" || kind === "checkbox") {
      const key = el.name || ("__" + n);
      const optLabel = ownLabel(el) || clean(el.value);
      if (!groups.has(key)) {
        const ref = "f" + (n++);
        const g = { ref, label: groupLabel(el) || optLabel, kind, required, options: [], name: el.name || "" };
        groups.set(key, g); out.push(g);
      }
      const g = groups.get(key);
      el.setAttribute("data-jg-ref", g.ref);
      el.setAttribute("data-jg-opt", String(g.options.length));
      g.options.push(optLabel);
      g.required = g.required || required;
      continue;
    }
    const ref = "f" + (n++);
    el.setAttribute("data-jg-ref", ref);
    let label = ownLabel(el) || groupLabel(el) || textOf(wrapper?.querySelector("label")) || clean(el.placeholder) || clean(el.name);
    let options = [];
    if (kind === "select") {
      options = [...el.options].map((o) => clean(o.textContent))
        .filter((o) => o && !/^(select|choose|please select|--)/i.test(o));
    }
    out.push({ ref, label, kind, required, options, name: el.name || "" });
  }
  for (const el of root.querySelectorAll('button[aria-haspopup="listbox"]')) {
    if (el.disabled || !visible(el)) continue;
    const ref = "f" + (n++);
    el.setAttribute("data-jg-ref", ref);
    const box = el.closest("[data-automation-id^='formField-'], .field, fieldset") || el.parentElement;
    const lab = box && box.querySelector("label, legend");
    const label = ownLabel(el) || textOf(lab) || groupLabel(el);
    const required = el.getAttribute("aria-required") === "true" || /[*✱]\s*$/.test(label);
    out.push({ ref, label, kind: "listbox", required, options: [], name: el.name || "" });
  }
  for (const f of out) {
    if (/[*✱]\s*$/.test(f.label)) { f.required = true; f.label = clean(f.label.replace(/[*✱]\s*$/, "")); }
    // a single checkbox's own text is its label (e.g. "I agree to the privacy notice")
    if (f.kind === "checkbox" && f.options.length === 1 && !f.label) f.label = f.options[0];
  }
  return out;
}
"""


def parse(raw: list[dict]) -> list[FormField]:
    return [FormField(ref=r["ref"], label=r.get("label") or "", kind=r.get("kind") or "unknown",
                      required=bool(r.get("required")), options=list(r.get("options") or []),
                      name=r.get("name") or "")
            for r in raw]


PLACEHOLDER_OPTION = ("select one", "select", "choose one", "please select", "--")


def listbox_options(page, fields: list[FormField]) -> None:
    """Fill in the options of every ``listbox`` field by opening it and reading the list."""
    for f in fields:
        if f.kind != "listbox":
            continue
        button = page.locator(f'[data-jg-ref="{f.ref}"]').first
        try:
            button.click(timeout=3000)
            page.locator("[role=listbox] [role=option], [role=option]").first.wait_for(timeout=3000)
            texts = [t.strip() for t in page.locator("[role=listbox] [role=option], [role=option]").all_inner_texts()]
            f.options = [t for t in dict.fromkeys(texts) if t and t.lower() not in PLACEHOLDER_OPTION]
        except Exception:                             # no list appeared: the filler will ask
            f.options = []
        finally:
            page.keyboard.press("Escape")
