# -*- coding: utf-8 -*-
"""Robust MSP Apply Now walker — dumps every screen until Submit page."""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "scripts" / "msp_flow_pages.json"


def capture(page, pages: list) -> dict:
    data = page.evaluate(
        """() => {
      const h1 = (document.querySelector('h1') || {}).innerText || '';
      const title = document.title || '';
      const url = location.href;
      const body = (document.querySelector('#content-body, form') || document.body)
        .innerText.replace(/\\n{3,}/g, '\\n\\n').slice(0, 7000);
      const labels = [];
      const seen = new Set();
      for (const el of document.querySelectorAll('form label, form legend, form th, form td.question, .question')) {
        const t = (el.innerText || '').replace(/\\s+/g, ' ').trim();
        if (t && t.length > 1 && t.length < 220 && !seen.has(t)) { seen.add(t); labels.push(t); }
      }
      const fields = Array.from(document.querySelectorAll(
        'input[type=text],input[type=tel],input[type=email],textarea,select'
      )).map(el => ({id: el.id, name: el.name, type: el.type || el.tagName.toLowerCase()}))
        .filter(f => f.id || f.name);
      const checks = Array.from(document.querySelectorAll('input[type=checkbox]')).map(c => {
        const labEl = document.querySelector(`label[for="${c.id}"]`) || c.parentElement;
        return {
          id: c.id, checked: !!c.checked,
          label: labEl && labEl.innerText ? labEl.innerText.replace(/\\s+/g,' ').trim().slice(0,160) : ''
        };
      });
      const radioNames = [...new Set(Array.from(document.querySelectorAll('input[type=radio]')).map(r => r.name))];
      const buttons = Array.from(document.querySelectorAll('input[type=button],input[type=submit],button'))
        .map(b => (b.value || b.innerText || '').replace(/\\s+/g,' ').trim()).filter(Boolean).slice(0, 25);
      const nav = Array.from(document.querySelectorAll('a')).map(a => a.innerText.replace(/\\s+/g,' ').trim())
        .filter(t => /^(ZIP Code|Your Needs|About You|Address|Household|Contacts|Contact|Client|Income|Vehicles|Resources|Expenses|Comments|Summary|Signature|Authorized|Declaration|Child)/i.test(t));
      const navU=[]; const ns=new Set();
      for (const t of nav) { if (!ns.has(t)) { ns.add(t); navU.push(t); } }
      return {h1, title, url, labels: labels.slice(0,100), fields: fields.slice(0,80),
              checks, radioNames, buttons, nav: navU.slice(0,40), body};
    }"""
    )
    pages.append(data)
    print(f"[{len(pages)}] {data['h1']!r}")
    return data


def close_saw(page):
    btn = page.get_by_role("button", name="Close")
    if btn.count():
        try:
            btn.first.click(timeout=1500)
            time.sleep(0.3)
        except Exception:
            pass


def click_next(page):
    try:
        with page.expect_navigation(timeout=25000, wait_until="domcontentloaded"):
            page.evaluate(
                """() => {
              try { allowConfirm=false; redirect2Home=false; } catch(e) {}
              if (typeof onNext === 'function') onNext();
              else {
                const b = document.querySelector('input[name=next]');
                if (b) b.click();
              }
            }"""
            )
    except Exception as exc:
        print(" next nav:", type(exc).__name__, str(exc)[:80])
        time.sleep(1.2)
    time.sleep(0.4)


def click_attention_yes(page) -> bool:
    # Visible Attention dialog Yes
    loc = page.locator(".ui-dialog:visible button:has-text('Yes'), .ui-dialog-buttonset button:has-text('Yes')")
    if loc.count():
        try:
            loc.first.click(timeout=2000)
            time.sleep(0.4)
            return True
        except Exception:
            pass
    clicked = page.evaluate(
        """() => {
      // Prefer dialog that mentions continue / healthplanfinder
      const dialogs = Array.from(document.querySelectorAll('.ui-dialog'));
      for (const d of dialogs) {
        const text = d.innerText || '';
        if (!/do you wish to continue|healthplanfinder|attention/i.test(text)) continue;
        // force show
        d.style.display = 'block';
        const yes = Array.from(d.querySelectorAll('button, input[type=button]'))
          .find(b => /^\\s*yes\\s*$/i.test((b.innerText || b.value || '').trim()));
        if (yes) { yes.click(); return 'dialog-yes'; }
      }
      const yes = Array.from(document.querySelectorAll('button, input[type=button]'))
        .find(b => /^\\s*yes\\s*$/i.test((b.innerText || b.value || '').trim()) && b.offsetParent !== null);
      if (yes) { yes.click(); return 'visible-yes'; }
      return 'none';
    }"""
    )
    print(" attention yes:", clicked)
    time.sleep(0.4)
    return clicked != "none"


def fill_about_you(page):
    page.fill("#FirstName", "Test")
    page.fill("#LastName", "Applicant")
    page.evaluate(
        """() => {
      const yes = document.getElementById('includeBenefit1');
      if (yes) { yes.checked = true; yes.click(); }
      const mm = document.getElementById('mm'); if (mm) mm.value = '01';
      const dd = document.getElementById('dd'); if (dd) dd.value = '15';
      const yy = document.getElementById('yy'); if (yy) yy.value = '1950';
      ['mm','dd','yy'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.dispatchEvent(new Event('change', {bubbles:true}));
      });
      const ms = document.getElementById('maritalStatus');
      if (ms) { ms.value = '6'; ms.dispatchEvent(new Event('change', {bubbles:true})); }
      const male = document.getElementById('sexCd1');
      if (male) { male.checked = true; male.click(); }
      const dm = document.getElementById('dataModified'); if (dm) dm.value = 'Y';
    }"""
    )


def heuristic_fill(page, h1: str):
    page.evaluate(
        """(h1) => {
      const setVal = (el, val) => {
        if (!el) return;
        el.value = val;
        el.dispatchEvent(new Event('input', {bubbles:true}));
        el.dispatchEvent(new Event('change', {bubbles:true}));
      };
      const dm = document.getElementById('dataModified'); if (dm) dm.value = 'Y';

      if (/address/i.test(h1)) {
        const street = document.querySelector('#streetLine1, #homeStreet1, input[name*=Street1], input[name*=street1], input[name*=streetLine1 i]');
        setVal(street, '100 Test Street');
        const city = document.querySelector('#city, input[name*=city i]');
        setVal(city, 'Seattle');
        const zip = document.querySelector('#zip, #zipCode, input[name*=zip i]:not([type=hidden])');
        setVal(zip, '98101');
        const state = document.querySelector('select[name*=state i], #state');
        if (state) {
          for (const o of state.options) {
            if (o.value === 'WA' || /Washington/i.test(o.text)) { state.value = o.value; break; }
          }
          state.dispatchEvent(new Event('change', {bubbles:true}));
        }
        const same = document.querySelector('input[type=checkbox][id*=same i], input[type=checkbox][name*=same i]');
        if (same && !same.checked) same.click();
        return;
      }

      if (/contact/i.test(h1)) {
        const phoneInputs = Array.from(document.querySelectorAll('input[type=text]'))
          .filter(el => /phone/i.test(el.id + el.name) && !el.disabled);
        if (phoneInputs.length >= 3) {
          setVal(phoneInputs[0], '206');
          setVal(phoneInputs[1], '555');
          setVal(phoneInputs[2], '0100');
        } else if (phoneInputs.length) setVal(phoneInputs[0], '2065550100');
        const sel = document.querySelector('select');
        if (sel && sel.options.length > 1) {
          sel.selectedIndex = Math.min(1, sel.options.length - 1);
          sel.dispatchEvent(new Event('change', {bubbles:true}));
        }
        return;
      }

      // Default: choose No for unanswered radios; 0 for money-like blanks; At Home if present
      const names = [...new Set(Array.from(document.querySelectorAll('input[type=radio]')).map(r => r.name))];
      for (const name of names) {
        const group = Array.from(document.querySelectorAll(`input[type=radio][name="${CSS.escape(name)}"]`));
        if (!group.length || group.some(r => r.checked)) continue;
        let choice = group.find(r => {
          const lab = ((document.querySelector(`label[for="${r.id}"]`) || r.parentElement || {}).innerText || '');
          return /\\bno\\b/i.test(lab);
        });
        if (!choice) {
          choice = group.find(r => /at home/i.test(((document.querySelector(`label[for="${r.id}"]`) || r.parentElement || {}).innerText || '') + r.value));
        }
        (choice || group[group.length - 1]).click();
      }
      for (const el of document.querySelectorAll('input[type=text]')) {
        if (el.value) continue;
        if (/redirectPage|dataModified|action|helpPage|warning|Encrypted|prev/i.test(el.id + el.name)) continue;
        if (/amount|income|rent|cash|resource|asset|money|total|value/i.test(el.id + el.name + (el.placeholder||''))) {
          setVal(el, '0');
        }
      }
      // Yes for covered by health insurance / Medicare-ish if question present and unanswered
      for (const name of names) {
        const group = Array.from(document.querySelectorAll(`input[type=radio][name="${CSS.escape(name)}"]`));
        if (!group.length || group.some(r => r.checked)) continue;
        const around = group[0].closest('tr,fieldset,div') ;
        const txt = (around && around.innerText) || '';
        if (/covered by health insurance|medicare/i.test(txt)) {
          const yes = group.find(r => /\\byes\\b/i.test(((document.querySelector(`label[for="${r.id}"]`) || r.parentElement || {}).innerText || '')));
          if (yes) yes.click();
        }
      }
    }""",
        h1,
    )


def main():
    pages = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(
            "https://www.washingtonconnection.org/eapplication/home.go?action=Introduction&source=",
            wait_until="domcontentloaded",
        )
        close_saw(page)
        capture(page, pages)
        click_next(page)
        capture(page, pages)  # About
        click_next(page)
        capture(page, pages)  # ZIP
        page.fill("#zipCode", "98101")
        page.evaluate("() => { const dm=document.getElementById('dataModified'); if(dm) dm.value='Y'; }")
        click_next(page)
        capture(page, pages)  # Your Needs

        # MSP checkbox + Attention Yes
        page.evaluate("() => { const ms=document.getElementById('MS'); if(ms && !ms.checked) ms.click(); }")
        time.sleep(1.0)
        click_attention_yes(page)
        time.sleep(0.5)
        # ensure checked
        page.evaluate(
            """() => {
          const ms=document.getElementById('MS');
          if (ms) ms.checked = true;
          const dm=document.getElementById('dataModified'); if(dm) dm.value='Y';
        }"""
        )
        click_next(page)
        # if attention appears on next, yes again
        if page.locator("h1").count() and "Your Needs" in page.locator("h1").inner_text():
            click_attention_yes(page)
            page.evaluate("() => { const ms=document.getElementById('MS'); if(ms) ms.checked=true; }")
            click_next(page)
        capture(page, pages)

        if pages[-1]["h1"] == "About You":
            fill_about_you(page)
            click_next(page)
            capture(page, pages)

        for _ in range(40):
            h1 = pages[-1]["h1"]
            body = (pages[-1].get("body") or "").lower()
            if "system error" in h1.lower() or "session expired" in h1.lower():
                break
            if "submit application" in body or "submit application" in h1.lower():
                break
            heuristic_fill(page, h1)
            before = (pages[-1]["h1"], pages[-1]["url"])
            click_next(page)
            # handle any attention dialogs after next
            click_attention_yes(page)
            capture(page, pages)
            if (pages[-1]["h1"], pages[-1]["url"]) == before:
                pages[-1]["stuck"] = True
                pages[-1]["errors"] = page.evaluate(
                    """() => Array.from(document.querySelectorAll('.error, .errorText, font[color=\"red\"], .msgError, .errormessage'))
                      .map(e => (e.innerText||'').trim()).filter(Boolean).slice(0, 25)"""
                )
                print("STUCK", pages[-1].get("errors"))
                # dump required-looking empty fields
                pages[-1]["emptyFields"] = page.evaluate(
                    """() => Array.from(document.querySelectorAll('input[type=text],select,textarea'))
                      .filter(el => !el.value && el.offsetParent !== null)
                      .map(el => ({id:el.id,name:el.name,type:el.type||el.tagName}))
                      .slice(0,40)"""
                )
                break

        browser.close()

    OUT.write_text(json.dumps(pages, indent=2), encoding="utf-8")
    print("Wrote", len(pages), "pages to", OUT)


if __name__ == "__main__":
    main()
