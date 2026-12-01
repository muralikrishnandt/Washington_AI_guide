# -*- coding: utf-8 -*-
"""Walk Washington Healthplanfinder guest Apple Health apply path; dump screens."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "scripts" / "hpf_flow_pages.json"
PORTAL = (
    "https://www.wahealthplanfinder.org/HBEWeb/Annon_DisplayHomePage.action"
    "?request_locale=en"
)


def save(pages):
    OUT.write_text(json.dumps(pages, indent=2), encoding="utf-8")


def capture(page, pages, note=""):
    data = page.evaluate(
        """() => {
      document.querySelectorAll('.modal-backdrop').forEach(b => b.remove());
      const h1 = (document.querySelector('h1') || {}).innerText || '';
      const h2s = Array.from(document.querySelectorAll('h2,h3'))
        .map(el => (el.innerText || '').replace(/\\s+/g,' ').trim())
        .filter(Boolean).slice(0, 25);
      const labels = [];
      const seen = new Set();
      for (const el of document.querySelectorAll('label, legend')) {
        const t = (el.innerText || '').replace(/\\s+/g, ' ').trim();
        if (t && t.length > 1 && t.length < 260 && !seen.has(t)) {
          seen.add(t); labels.push(t);
        }
      }
      function elVisible(el) {
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
      }
      const buttons = Array.from(document.querySelectorAll('button, input[type=submit], input[type=button], a.btn'))
        .filter(el => elVisible(el))
        .map(el => (el.innerText || el.value || '').replace(/\\s+/g,' ').trim())
        .filter(t => t && t.length < 100)
        .slice(0, 40);
      const selects = Array.from(document.querySelectorAll('select')).map(s => ({
        id: s.id, name: s.name,
        options: Array.from(s.options).map(o => o.text.trim()).slice(0, 20)
      })).slice(0, 20);
      const body = (document.body.innerText || '').replace(/\\n{3,}/g, '\\n\\n').slice(0, 9000);
      return {
        h1, h2s, title: document.title, url: location.href,
        labels: labels.slice(0, 160), buttons, selects, body
      };
    }"""
    )
    data["note"] = note
    pages.append(data)
    save(pages)
    print(f"[{len(pages)}] {data.get('h1')!r} | {note} | {data.get('url','')[:80]}")
    return data


def click_visible(page, pattern, role="button"):
    loc = page.get_by_role(role, name=re.compile(pattern, re.I))
    n = loc.count()
    for i in range(n):
        el = loc.nth(i)
        try:
            if el.is_visible():
                el.click(timeout=3000)
                return True
        except Exception:
            continue
    return False


def dismiss_modals(page):
    for pat in (
        r"^no,?\\s*skip$",
        r"^ok$",
        r"^continue$",
        r"^save$",
        r"^yes$",
        r"^select$",
        r"^close$",
    ):
        try:
            click_visible(page, pat)
            time.sleep(0.4)
        except Exception:
            pass


def main():
    pages = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={"width": 1360, "height": 900})
        page = context.new_page()
        page.set_default_timeout(25000)

        page.goto(PORTAL, wait_until="domcontentloaded")
        time.sleep(2)
        capture(page, pages, "sign in")

        if click_visible(page, r"create one now", role="link") or click_visible(
            page, r"create an account", role="link"
        ):
            time.sleep(2)
        capture(page, pages, "create account")

        if click_visible(page, r"skip account creation"):
            time.sleep(1.5)
            capture(page, pages, "skip modal")
            # Don't miss out modal
            if click_visible(page, r"no,?\\s*skip"):
                time.sleep(2.5)
            else:
                # fallback JS
                page.evaluate(
                    """() => {
                      const b = Array.from(document.querySelectorAll('button,a'))
                        .find(x => /no,?\\s*skip/i.test((x.innerText||'')));
                      if (b) b.click();
                    }"""
                )
                time.sleep(2.5)

        capture(page, pages, "after skip -> expect About You")

        # ABOUT YOU fill
        try:
            page.get_by_label(re.compile(r"first name", re.I)).first.fill("Maya")
            page.get_by_label(re.compile(r"last name", re.I)).first.fill("GuideTest")
            page.get_by_label(re.compile(r"date of birth", re.I)).first.fill("03/15/1992")
        except Exception as e:
            print("name fill err", e)

        # Sex Female
        try:
            page.get_by_role("radio", name=re.compile(r"^female$", re.I)).first.check(force=True)
        except Exception:
            page.locator("text=Female").first.click()

        # Who applying for - Myself
        try:
            sel = page.get_by_label(re.compile(r"who are you applying for", re.I))
            if sel.count():
                sel.first.select_option(label=re.compile(r"myself$", re.I))
            else:
                page.locator("select").first.select_option(index=1)
        except Exception as e:
            print("who apply err", e)
            try:
                page.evaluate(
                    """() => {
                      const s = Array.from(document.querySelectorAll('select'))
                        .find(x => /apply/i.test((x.id||'')+(x.name||'')+((x.labels&&x.labels[0]&&x.labels[0].innerText)||'')));
                      if (!s) return;
                      const opt = Array.from(s.options).find(o => /myself$/i.test(o.text.trim()) && !/others/i.test(o.text));
                      if (opt) { s.value = opt.value; s.dispatchEvent(new Event('change', {bubbles:true})); }
                    }"""
                )
            except Exception:
                pass

        # Apple Health / savings Yes
        page.evaluate(
            """() => {
              const labels = Array.from(document.querySelectorAll('label'));
              const q = labels.find(l => /apple health|savings programs/i.test(l.innerText||''));
              // find yes radio in same fieldset/container
              const root = (q && (q.closest('fieldset,.form-group,.row,div'))) || document;
              const yes = Array.from(root.querySelectorAll('input[type=radio]')).find(r => {
                const lab = document.querySelector('label[for=\"'+r.id+'\"]');
                return lab && /^\\s*yes\\s*$/i.test(lab.innerText);
              });
              if (yes) yes.click();
              const ai = labels.find(l => /american indian|alaska native/i.test(l.innerText||''));
              const root2 = (ai && (ai.closest('fieldset,.form-group,.row,div'))) || document;
              const no = Array.from(root2.querySelectorAll('input[type=radio]')).find(r => {
                const lab = document.querySelector('label[for=\"'+r.id+'\"]');
                return lab && /^\\s*no\\s*$/i.test(lab.innerText);
              });
              if (no) no.click();
              const priv = Array.from(document.querySelectorAll('input[type=checkbox]'))
                .find(c => /privacy/i.test(((document.querySelector('label[for=\"'+c.id+'\"]')||{}).innerText)||c.name||''));
              if (priv && !priv.checked) priv.click();
            }"""
        )
        time.sleep(0.5)
        capture(page, pages, "about you filled (no SSN)")

        # Try Next — may fail without SSN; that's ok, capture validation
        if click_visible(page, r"^next$"):
            time.sleep(2.5)
            dismiss_modals(page)
            capture(page, pages, "after about you next")

        # Walk subsequent pages if we advanced
        for step in range(15):
            h1 = ""
            try:
                h1 = page.locator("h1").first.inner_text(timeout=2000)
            except Exception:
                pass
            title = page.title()
            blob = f"{h1} {title}"
            if re.search(
                r"sign.*(and )?submit|submit your application|eligibility result|shop (for )?plan",
                blob,
                re.I,
            ):
                capture(page, pages, "reached submit/results — stop")
                break

            # Light fills for common pages
            page.evaluate(
                """() => {
                  // phone
                  const phone = document.querySelector('input[type=tel], input[id*=phone i], input[name*=phone i]');
                  if (phone && !phone.value) phone.value = '2065550100';
                  // zip
                  const zip = Array.from(document.querySelectorAll('input')).find(i => /zip/i.test(i.id+i.name+(i.placeholder||'')));
                  if (zip && !zip.value) { zip.value = '98101'; zip.dispatchEvent(new Event('input',{bubbles:true})); }
                  // city
                  const city = Array.from(document.querySelectorAll('input')).find(i => /city/i.test(i.id+i.name));
                  if (city && !city.value) city.value = 'Seattle';
                  // street
                  const st = Array.from(document.querySelectorAll('input')).find(i => /street|address.?line|addr1/i.test(i.id+i.name));
                  if (st && !st.value) st.value = '100 Test St';
                }"""
            )

            advanced = False
            for pat in (r"^next$", r"^continue$", r"^save and continue$"):
                if click_visible(page, pat):
                    advanced = True
                    time.sleep(2.2)
                    dismiss_modals(page)
                    capture(page, pages, f"after {pat} step {step}")
                    break
            if not advanced:
                capture(page, pages, f"stuck step {step}")
                break

        print(f"Done. {len(pages)} pages -> {OUT}")
        time.sleep(1)
        browser.close()


if __name__ == "__main__":
    main()
