# -*- coding: utf-8 -*-
"""Walk Washington Connection MSP Apply Now flow and dump each screen.

Stops before final Submit Application. Uses clearly fictitious test data.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "scripts" / "msp_flow_pages.json"
BASE = "https://www.washingtonconnection.org"


def capture(page, pages: list) -> dict:
    data = page.evaluate(
        """() => {
      const h1 = (document.querySelector('h1') || {}).innerText || '';
      const title = document.title || '';
      const url = location.href;
      const nav = Array.from(document.querySelectorAll('#leftNav a, .leftNav a, a'))
        .map(a => a.innerText.replace(/\\s+/g, ' ').trim())
        .filter(t => /ZIP|Needs|About|Address|Household|Contact|Client|Income|Vehicle|Resource|Expense|Comment|Summary|Signature|Authorized|Child|Declaration|Consent|Rights/i.test(t));
      const seen = new Set();
      const navUniq = [];
      for (const t of nav) {
        if (!seen.has(t) && t.length < 60) { seen.add(t); navUniq.push(t); }
      }
      const body = (document.querySelector('form') || document.body).innerText
        .replace(/\\n{3,}/g, '\\n\\n').slice(0, 6000);
      const labels = Array.from(document.querySelectorAll('form label, form legend, form th'))
        .map(el => el.innerText.replace(/\\s+/g, ' ').trim())
        .filter(t => t && t.length > 1 && t.length < 200);
      const lseen = new Set();
      const labelUniq = [];
      for (const t of labels) {
        if (!lseen.has(t)) { lseen.add(t); labelUniq.push(t); }
      }
      const checks = Array.from(document.querySelectorAll('input[type=checkbox]')).map(c => {
        const labEl = document.querySelector(`label[for="${c.id}"]`) || c.parentElement;
        const label = labEl && labEl.innerText ? labEl.innerText : '';
        return {
          id: c.id,
          name: c.name,
          checked: c.checked,
          label: String(label).replace(/\\s+/g, ' ').trim().slice(0, 160),
        };
      });
      const radios = {};
      for (const r of document.querySelectorAll('input[type=radio]')) {
        radios[r.name] = (radios[r.name] || 0) + 1;
      }
      const fields = Array.from(document.querySelectorAll(
        'input[type=text],input[type=tel],input[type=email],input[type=password],textarea,select'
      )).map(el => ({
        id: el.id,
        name: el.name,
        type: el.type || el.tagName.toLowerCase(),
        maxLength: el.maxLength,
      })).filter(f => f.id || f.name);
      const buttons = Array.from(document.querySelectorAll(
        'input[type=button],input[type=submit],button'
      )).map(el => (el.value || el.innerText || '').replace(/\\s+/g, ' ').trim())
        .filter(Boolean).slice(0, 20);
      return {
        h1, title, url, nav: navUniq.slice(0, 40), labels: labelUniq.slice(0, 80),
        checks, radios, fields: fields.slice(0, 80), buttons, body,
      };
    }"""
    )
    pages.append(data)
    print(f"[{len(pages)}] {data.get('h1') or data.get('title')} :: {data.get('url','')[:80]}")
    return data


def close_modal(page) -> None:
    for label in ("Close", "OK", "Yes"):
        loc = page.get_by_role("button", name=re.compile(f"^{label}$", re.I))
        if loc.count():
            try:
                loc.first.click(timeout=1500)
                page.wait_for_timeout(400)
                return
            except Exception:
                pass
    # dialog yes via locator text
    yes = page.locator("button:has-text('Yes'), input[value='Yes']")
    if yes.count():
        try:
            yes.first.click(timeout=1000)
        except Exception:
            pass


def click_next(page) -> None:
    try:
        with page.expect_navigation(timeout=20000, wait_until="domcontentloaded"):
            page.evaluate(
                """() => {
              try { allowConfirm = false; redirect2Home = false; } catch (e) {}
              if (typeof onNext === 'function') { onNext(); return; }
              const btn = document.querySelector('input[name="next"]');
              if (btn) btn.click();
              else if (document.forms[0]) document.forms[0].submit();
            }"""
            )
    except Exception:
        page.wait_for_timeout(1200)
    page.wait_for_timeout(600)
    close_modal(page)


def fill_id(page, element_id: str, value: str) -> None:
    page.evaluate(
        """([id, value]) => {
      const el = document.getElementById(id);
      if (!el) return false;
      el.focus();
      el.value = value;
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      el.blur();
      return true;
    }""",
        [element_id, value],
    )


def click_id(page, element_id: str) -> None:
    page.evaluate(
        """(id) => {
      const el = document.getElementById(id);
      if (!el) return false;
      el.checked = true;
      el.click();
      return true;
    }""",
        element_id,
    )


def main() -> None:
    pages: list = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        page = context.new_page()
        page.goto(f"{BASE}/eapplication/home.go?action=Introduction&source=", wait_until="domcontentloaded")
        close_modal(page)
        capture(page, pages)  # Introduction
        click_next(page)
        capture(page, pages)  # About
        click_next(page)
        capture(page, pages)  # ZIP
        fill_id(page, "zipCode", "98101")
        fill_id(page, "dataModified", "Y")
        click_next(page)
        # possible zip warning dialog
        close_modal(page)
        page.wait_for_timeout(500)
        capture(page, pages)  # Your Needs
        # check MSP only and confirm Attention popup
        page.evaluate(
            """() => {
          const ms = document.getElementById('MS');
          if (ms && !ms.checked) ms.click();
        }"""
        )
        page.wait_for_timeout(1000)
        # Attention popup: prefer visible Yes in dialogs
        handled = page.evaluate(
            """() => {
          const dialog = document.querySelector('.ui-dialog, #dialog, .modal, [role=dialog]');
          const scope = dialog || document;
          const btns = Array.from(scope.querySelectorAll('button, input[type=button], input[type=submit], a'));
          const yes = btns.find(b => /^\\s*yes\\s*$/i.test((b.innerText || b.value || '').trim()));
          if (yes) { yes.click(); return 'yes'; }
          // some pages use hidden yesbtn + showdialog
          if (typeof showdialog === 'function') {
            // already shown by checkbox handler
          }
          const anyYes = Array.from(document.querySelectorAll('button, input[type=button]'))
            .find(b => /^\\s*yes\\s*$/i.test((b.innerText || b.value || '').trim()) && b.offsetParent !== null);
          if (anyYes) { anyYes.click(); return 'anyYes'; }
          return 'none';
        }"""
        )
        print("MSP popup:", handled)
        page.wait_for_timeout(600)
        # ensure still checked
        page.evaluate(
            """() => { const ms = document.getElementById('MS'); if (ms && !ms.checked) ms.checked = true; const dm=document.getElementById('dataModified'); if(dm) dm.value='Y'; }"""
        )
        click_next(page)
        page.wait_for_timeout(800)
        # if still Your Needs, try Yes again then Next
        if "Your Needs" in (page.locator("h1").inner_text() if page.locator("h1").count() else ""):
            page.evaluate(
                """() => {
              const btns = Array.from(document.querySelectorAll('button, input[type=button]'));
              const yes = btns.find(b => /^\\s*yes\\s*$/i.test((b.innerText || b.value || '').trim()));
              if (yes) yes.click();
              const ms = document.getElementById('MS'); if (ms) ms.checked = true;
            }"""
            )
            page.wait_for_timeout(400)
            click_next(page)
        capture(page, pages)  # About You (hopefully)

        # About You fictitious data — leave SSN blank
        fill_id(page, "FirstName", "Test")
        fill_id(page, "MiddleName", "")
        fill_id(page, "LastName", "Applicant")
        click_id(page, "includeBenefit1")
        fill_id(page, "mm", "01")
        fill_id(page, "dd", "15")
        fill_id(page, "yy", "1950")
        page.evaluate(
            """() => {
          const s = document.getElementById('maritalStatus');
          if (s) { s.value = '6'; s.dispatchEvent(new Event('change', { bubbles: true })); }
        }"""
        )
        click_id(page, "sexCd1")
        fill_id(page, "dataModified", "Y")
        click_next(page)
        capture(page, pages)

        # Walk remaining pages with heuristic fills, max 35 pages, stop before submit
        for i in range(35):
            h1 = (pages[-1].get("h1") or "").lower()
            title = (pages[-1].get("title") or "").lower()
            body = pages[-1].get("body") or ""
            if "system error" in h1 or "session expired" in h1:
                break
            if "submit application" in body.lower() or "submit application" in h1:
                # capture submit page then stop without submitting
                break
            if "confirmation" in h1 and "application" in body.lower():
                break

            # Heuristic fills by page
            if "address" in h1:
                # homeless no / acp no if present
                page.evaluate(
                    """() => {
                  const homeless = document.querySelector('input[id*=homeless i], input[name*=homeless i]');
                  if (homeless && homeless.type === 'checkbox') homeless.checked = false;
                  const acp = document.querySelector('input[id*=acp i], input[name*=acp i], input[id*=confidential i]');
                  if (acp && acp.type === 'checkbox') acp.checked = false;
                  const set = (sel, val) => {
                    const el = document.querySelector(sel);
                    if (!el) return;
                    el.value = val;
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                  };
                  set('#streetLine1, #homeStreet1, input[name*=streetLine1 i], input[name*=Street1 i]', '100 Test Street');
                  set('#city, input[name*=city i]', 'Seattle');
                  set('#state, select[name*=state i]', 'WA');
                  const st = document.querySelector('select[name*=state i], #state');
                  if (st) {
                    for (const o of st.options) {
                      if (/WA|Washington/i.test(o.text) || o.value === 'WA') { st.value = o.value; break; }
                    }
                    st.dispatchEvent(new Event('change', { bubbles: true }));
                  }
                  set('#zip, #zipCode, input[name*=zip i]', '98101');
                  const same = document.querySelector('input[id*=same i], input[name*=sameAsHome i], input[name*=sameAddress i]');
                  if (same && same.type === 'checkbox' && !same.checked) same.click();
                  const dm = document.getElementById('dataModified'); if (dm) dm.value = 'Y';
                }"""
                )
            elif "household" in h1 or "family" in h1:
                # just Next if applicant already listed
                pass
            elif "contact" in h1:
                page.evaluate(
                    """() => {
                  const set = (id, val) => {
                    const el = document.getElementById(id);
                    if (!el) return;
                    el.value = val;
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                  };
                  // common phone split fields
                  const texts = Array.from(document.querySelectorAll('input[type=text]'))
                    .filter(el => /phone|Phone|tel/i.test(el.id + el.name));
                  if (texts.length >= 3) {
                    texts[0].value = '206'; texts[1].value = '555'; texts[2].value = '0100';
                    texts.forEach(el => {
                      el.dispatchEvent(new Event('input', { bubbles: true }));
                      el.dispatchEvent(new Event('change', { bubbles: true }));
                    });
                  } else if (texts.length) {
                    texts[0].value = '2065550100';
                    texts[0].dispatchEvent(new Event('change', { bubbles: true }));
                  }
                  // pick first phone type if select
                  const sel = document.querySelector('select');
                  if (sel && sel.options.length > 1) {
                    sel.selectedIndex = 1;
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                  }
                  const dm = document.getElementById('dataModified'); if (dm) dm.value = 'Y';
                }"""
                )
            else:
                # generic: answer No to unanswered required radios where sensible,
                # fill first empty required-looking money fields with 0
                page.evaluate(
                    """() => {
                  // group radios by name; if none checked, choose No/false/0 option when present
                  const names = [...new Set(Array.from(document.querySelectorAll('input[type=radio]')).map(r => r.name))];
                  for (const name of names) {
                    const group = Array.from(document.querySelectorAll(`input[type=radio][name="${name}"]`));
                    if (group.some(r => r.checked)) continue;
                    const no = group.find(r => {
                      const lab = (document.querySelector(`label[for="${r.id}"]`) || r.parentElement || {}).innerText || '';
                      return /\\bno\\b/i.test(lab) || /^(N|0|false)$/i.test(r.value);
                    });
                    (no || group[group.length - 1]).click();
                  }
                  for (const el of document.querySelectorAll('input[type=text]')) {
                    if (el.value) continue;
                    if (el.id in {redirectPage:1, dataModified:1, action:1, helpPage:1}) continue;
                    if (/amount|income|rent|cash|resource|asset|money|total/i.test(el.id + el.name)) {
                      el.value = '0';
                      el.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                  }
                  // living arrangement At Home if present
                  const atHome = Array.from(document.querySelectorAll('input[type=radio], option'))
                    .find(el => /at home/i.test(el.innerText || el.value || ''));
                  if (atHome && atHome.tagName === 'INPUT') atHome.click();
                  if (atHome && atHome.tagName === 'OPTION') {
                    atHome.selected = true;
                    atHome.parentElement.dispatchEvent(new Event('change', { bubbles: true }));
                  }
                  const dm = document.getElementById('dataModified'); if (dm) dm.value = 'Y';
                }"""
                )

            before = pages[-1].get("url")
            before_h1 = pages[-1].get("h1")
            click_next(page)
            page.wait_for_timeout(500)
            close_modal(page)
            # click Yes on attention dialogs that appear after next
            for _ in range(2):
                y = page.locator(".ui-dialog-buttonset button:has-text('Yes'), button:has-text('Yes'), input[value='Yes']")
                if y.count():
                    try:
                        y.first.click(timeout=800)
                        page.wait_for_timeout(400)
                    except Exception:
                        break
                else:
                    break
            capture(page, pages)
            if pages[-1].get("url") == before and pages[-1].get("h1") == before_h1:
                # stuck — try to collect validation errors and stop
                pages[-1]["stuck"] = True
                pages[-1]["errors"] = page.evaluate(
                    """() => Array.from(document.querySelectorAll('.error, .errorText, font[color=red], .msgError'))
                      .map(e => e.innerText.trim()).filter(Boolean).slice(0, 20)"""
                )
                break

        browser.close()

    OUT.write_text(json.dumps(pages, indent=2), encoding="utf-8")
    print(f"Wrote {len(pages)} pages to {OUT}")


if __name__ == "__main__":
    main()
