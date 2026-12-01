# -*- coding: utf-8 -*-
"""Walk MSP application end-to-end; dump each screen. Stops at Submit page."""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "scripts" / "msp_flow_pages.json"


def save(pages):
    OUT.write_text(json.dumps(pages, indent=2), encoding="utf-8")


def capture(page, pages):
    data = page.evaluate(
        """() => {
      const h1 = (document.querySelector('h1') || {}).innerText || '';
      const title = document.title || '';
      const url = location.href;
      const root = document.querySelector('#content-body, form') || document.body;
      const body = root.innerText.replace(/\\n{3,}/g, '\\n\\n').slice(0, 8000);
      const labels = [];
      const seen = new Set();
      for (const el of document.querySelectorAll('form label, form legend, form th')) {
        const t = (el.innerText || '').replace(/\\s+/g, ' ').trim();
        if (t && t.length > 1 && t.length < 240 && !seen.has(t)) { seen.add(t); labels.push(t); }
      }
      const fields = Array.from(document.querySelectorAll(
        'input[type=text],input[type=tel],input[type=email],textarea,select'
      )).map(el => ({id: el.id, name: el.name, type: el.type || el.tagName.toLowerCase()}))
        .filter(f => (f.id || f.name) && !/redirectPage|dataModified|action|helpPage|warning|Encrypted|prevZip|appProg/i.test((f.id||'')+(f.name||'')));
      const checks = Array.from(document.querySelectorAll('input[type=checkbox]')).map(c => {
        const labEl = document.querySelector(`label[for="${c.id}"]`) || c.parentElement;
        return {id: c.id, checked: !!c.checked, label: labEl && labEl.innerText ? labEl.innerText.replace(/\\s+/g,' ').trim().slice(0,160) : ''};
      });
      const radioGroups = {};
      for (const r of document.querySelectorAll('input[type=radio]')) {
        if (!radioGroups[r.name]) radioGroups[r.name] = [];
        const labEl = document.querySelector(`label[for="${r.id}"]`) || r.parentElement;
        radioGroups[r.name].push(labEl && labEl.innerText ? labEl.innerText.replace(/\\s+/g,' ').trim() : r.value);
      }
      const nav = [];
      const ns = new Set();
      for (const a of document.querySelectorAll('a')) {
        const t = a.innerText.replace(/\\s+/g,' ').trim();
        if (/^(ZIP Code|Your Needs|About You|Address|Household|Contacts|Contact Information|Client|Income|Vehicles|Resources|Expenses|Comments|Summary|Signature|Authorized|Declaration|Rights|Consent)/i.test(t) && !ns.has(t)) {
          ns.add(t); nav.push(t);
        }
      }
      return {h1, title, url, labels: labels.slice(0,120), fields: fields.slice(0,80),
              checks, radioGroups, nav: nav.slice(0,50), body};
    }"""
    )
    pages.append(data)
    save(pages)
    print(f"[{len(pages)}] {data['h1']!r}")
    return data


def close_saw(page):
    btn = page.get_by_role("button", name="Close")
    if btn.count():
        try:
            btn.first.click(timeout=1500)
            time.sleep(0.2)
        except Exception:
            pass


def safe_eval(page, expression, default=None):
    try:
        return page.evaluate(expression)
    except Exception:
        time.sleep(1.0)
        try:
            return page.evaluate(expression)
        except Exception:
            return default


def click_next(page):
    safe_eval(
        page,
        "() => { const dm=document.getElementById('dataModified'); if(dm) dm.value='Y'; try{allowConfirm=false;redirect2Home=false;}catch(e){} }",
    )
    # close any visible dialog first
    safe_eval(
        page,
        """() => {
      const $ = window.jQuery; if (!$) return;
      $('.ui-dialog:visible .ui-dialog-buttonset button').filter(function(){
        return /^\\s*(yes|ok|continue|save)\\s*$/i.test($(this).text());
      }).first().click();
    }""",
    )
    time.sleep(0.2)
    try:
        with page.expect_navigation(timeout=12000, wait_until="domcontentloaded"):
            page.locator('input[name="next"]').click(force=True)
    except Exception as exc:
        print("  next fail", type(exc).__name__, str(exc)[:100])
        # fallback
        safe_eval(
            page,
            """() => { try{allowConfirm=false;redirect2Home=false;}catch(e){} if (document.forms[0]) document.forms[0].submit(); }""",
        )
        time.sleep(1.5)
    time.sleep(0.3)


def jquery_yes(page):
    page.evaluate(
        """() => {
      const $ = window.jQuery; if (!$) return 'no$';
      // prefer Yes / OK / Continue / Save (USPS address dialog)
      const btn = $(".ui-dialog:visible .ui-dialog-buttonset button").filter(function(){
        return /^\\s*(yes|ok|continue|save|use this address|accept)\\s*$/i.test($(this).text());
      }).first();
      if (btn.length) { btn.click(); return 'yes'; }
      return 'none';
    }"""
    )
    time.sleep(0.4)


def dismiss_address_dialogs(page):
    """USPS / Home Address standardization dialogs use Save."""
    for _ in range(3):
        try:
            closed = page.evaluate(
                """() => {
              const $ = window.jQuery; if (!$) return false;
              const dlg = $('.ui-dialog:visible');
              if (!dlg.length) return false;
              const save = dlg.find('.ui-dialog-buttonset button').filter(function(){
                return /^\\s*(save|yes|ok|continue)\\s*$/i.test($(this).text());
              }).first();
              if (save.length) { save.click(); return true; }
              return false;
            }"""
            )
        except Exception:
            time.sleep(1.0)
            break
        if not closed:
            break
        time.sleep(0.8)


def fill_about_you(page):
    page.fill("#FirstName", "Test")
    page.fill("#LastName", "Applicant")
    page.evaluate(
        """() => {
      const yes = document.getElementById('includeBenefit1');
      if (yes) { yes.checked = true; yes.click(); }
      for (const [id,val] of [['mm','01'],['dd','15'],['yy','1950']]) {
        const el = document.getElementById(id); if (!el) continue;
        el.value = val; el.dispatchEvent(new Event('change', {bubbles:true}));
      }
      const ms = document.getElementById('maritalStatus');
      if (ms) { ms.value='6'; ms.dispatchEvent(new Event('change',{bubbles:true})); }
      const male = document.getElementById('sexCd1');
      if (male) { male.checked=true; male.click(); }
    }"""
    )


def heuristic_fill(page, h1: str):
    page.evaluate(
        """(h1) => {
      const setVal = (el, val) => {
        if (!el || el.disabled) return;
        el.value = val;
        el.dispatchEvent(new Event('input', {bubbles:true}));
        el.dispatchEvent(new Event('change', {bubbles:true}));
      };
      const dm = document.getElementById('dataModified'); if (dm) dm.value = 'Y';

      if (/address/i.test(h1)) {
        const byId = (id) => document.getElementById(id);
        setVal(byId('homeAddrLine1'), '100 Test Street');
        setVal(byId('homeCityName'), 'Seattle');
        const homeState = byId('homeStateName');
        if (homeState) {
          for (const o of homeState.options || []) {
            if (o.value === 'WA' || /Washington/i.test(o.text)) { homeState.value = o.value; break; }
          }
          homeState.dispatchEvent(new Event('change', {bubbles:true}));
        }
        setVal(byId('HomeZipCd1') || byId('homeZipCd1'), '98101');
        const same = byId('MailingInd');
        if (same && !same.checked) same.click();
        return;
      }

      if (/contact/i.test(h1)) {
        setVal(document.getElementById('phone1'), '206');
        setVal(document.getElementById('phone2'), '555');
        setVal(document.getElementById('phone3'), '0100');
        const type = document.querySelector('select[name="contactVOList[0].contactType"]');
        if (type && type.options.length > 1) {
          type.selectedIndex = 1;
          type.dispatchEvent(new Event('change', {bubbles:true}));
        }
        const who = document.querySelector('select[name="contactVOList[0].clientIdNum"]');
        if (who && who.options.length > 1) {
          who.selectedIndex = 1;
          who.dispatchEvent(new Event('change', {bubbles:true}));
        }
        return;
      }

      if (/household questions/i.test(h1)) {
        setVal(document.getElementById('moneyExpected'), '1200');
        setVal(document.getElementById('cashInHandAndBank'), '100');
        setVal(document.getElementById('rentOrMorgage'), '800');
        const live = document.getElementById('livingSituationCd');
        if (live) {
          for (const o of live.options) {
            if (/at home/i.test(o.text)) { live.value = o.value; break; }
          }
          live.dispatchEvent(new Event('change', {bubbles:true}));
        }
        return;
      }

      const labelOf = (r) => ((document.querySelector(`label[for="${r.id}"]`) || r.parentElement || {}).innerText || '');
      // Radios: default No (prefer value N), except Medicare / health insurance / citizenship / WA resident -> Yes
      const names = [...new Set(Array.from(document.querySelectorAll('input[type=radio]')).map(r => r.name))];
      for (const name of names) {
        const group = Array.from(document.querySelectorAll(`input[type=radio][name="${CSS.escape(name)}"]`));
        if (!group.length || group.some(r => r.checked)) continue;
        const around = (group[0].closest('tr,fieldset,div,table,td,li') || document.body).innerText || '';
        const wantYes = /covered by health insurance|medicare part|covered by medicare/i.test(around)
          || name === 'mcareInd' || name === 'hlthInsurInd' || name === 'usaCitizInd' || name === 'residentWaInd';
        if (wantYes) {
          const yes = group.find(r => r.value === 'Y' || /^\\s*yes\\s*$/i.test(labelOf(r)));
          if (yes) { yes.click(); continue; }
        }
        const no = group.find(r => r.value === 'N' || /^\\s*no\\s*$/i.test(labelOf(r)));
        (no || group[group.length-1]).click();
      }
      // Authorized representative explicit No
      if (/authorized representative/i.test(h1)) {
        const group = Array.from(document.querySelectorAll('input[type=radio][name=isQuestionAnswered]'));
        const no = group.find(r => r.value === 'N') || group[group.length - 1];
        if (no) no.click();
      }

      for (const el of document.querySelectorAll('input[type=text]')) {
        if (el.value || el.disabled) continue;
        if (/redirectPage|dataModified|action|helpPage|warning|Encrypted|prev|captcha|ssn/i.test(el.id+el.name)) continue;
        if (/amount|income|rent|cash|resource|asset|money|total|value|wage/i.test(el.id+el.name)) setVal(el, '0');
      }

      // select Other where helpful for insurance type
      for (const sel of document.querySelectorAll('select')) {
        if (sel.value && sel.selectedIndex > 0) continue;
        for (const o of sel.options) {
          if (/other/i.test(o.text)) { sel.value = o.value; sel.dispatchEvent(new Event('change',{bubbles:true})); break; }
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
        capture(page, pages)
        click_next(page)
        capture(page, pages)
        page.fill("#zipCode", "98101")
        click_next(page)
        capture(page, pages)

        # MSP
        page.evaluate("() => { const ms=document.getElementById('MS'); if(ms && !ms.checked) ms.click(); }")
        time.sleep(1.0)
        jquery_yes(page)
        page.evaluate("() => { const ms=document.getElementById('MS'); if(ms) ms.checked=true; }")
        click_next(page)
        capture(page, pages)

        if pages[-1]["h1"] == "About You":
            fill_about_you(page)
            click_next(page)
            capture(page, pages)

        # Dedicated address handling (USPS Save dialog)
        if "Address" in pages[-1]["h1"]:
            heuristic_fill(page, pages[-1]["h1"])
            click_next(page)
            dismiss_address_dialogs(page)
            time.sleep(0.5)
            try:
                if page.locator("h1").count() and "Address" in page.locator("h1").inner_text():
                    click_next(page)
                    dismiss_address_dialogs(page)
            except Exception:
                time.sleep(1.0)
            capture(page, pages)

        for _ in range(45):
            try:
                h1 = pages[-1]["h1"]
                body = (pages[-1].get("body") or "").lower()
                if any(x in h1.lower() for x in ("system error", "session expired")):
                    break
                if "submit application" in body or "submit application" in h1.lower():
                    break
                before = (pages[-1]["h1"], pages[-1].get("url"))
                heuristic_fill(page, h1)
                jquery_yes(page)
                click_next(page)
                dismiss_address_dialogs(page)
                jquery_yes(page)
                capture(page, pages)
                if (pages[-1]["h1"], pages[-1].get("url")) == before:
                    pages[-1]["stuck"] = True
                    pages[-1]["errors"] = safe_eval(
                        page,
                        """() => Array.from(document.querySelectorAll('.error,.errorText,font[color=\"red\"],.label-error,.errormessage'))
                          .map(e => (e.innerText||'').trim()).filter(Boolean).slice(0,30)""",
                        [],
                    )
                    pages[-1]["emptyFields"] = safe_eval(
                        page,
                        """() => Array.from(document.querySelectorAll('input[type=text],select,textarea'))
                          .filter(el => !el.value && el.offsetParent !== null)
                          .map(el => ({id:el.id,name:el.name})).slice(0,40)""",
                        [],
                    )
                    print("STUCK", pages[-1].get("errors"), (pages[-1].get("emptyFields") or [])[:10])
                    break
            except Exception as exc:
                print("loop error", type(exc).__name__, str(exc)[:120])
                time.sleep(1.2)
                try:
                    capture(page, pages)
                except Exception:
                    break

        browser.close()

    save(pages)
    print("Wrote", len(pages), "->", OUT)
    for i, pg in enumerate(pages, 1):
        print(f"{i:02d}. {pg['h1']}")


if __name__ == "__main__":
    main()
