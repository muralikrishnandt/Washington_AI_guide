import time
from playwright.sync_api import sync_playwright


def next_click(page):
    page.evaluate("() => { const dm=document.getElementById('dataModified'); if(dm) dm.value='Y'; try{allowConfirm=false;redirect2Home=false;}catch(e){} }")
    try:
        with page.expect_navigation(timeout=20000, wait_until="domcontentloaded"):
            page.locator('input[name="next"]').click(force=True)
        return True
    except Exception as e:
        print("nav fail", e)
        return False


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.goto(
            "https://www.washingtonconnection.org/eapplication/home.go?action=Introduction&source=",
            wait_until="domcontentloaded",
        )
        if page.get_by_role("button", name="Close").count():
            page.get_by_role("button", name="Close").click()
        for _ in range(2):
            next_click(page)
        page.fill("#zipCode", "98101")
        next_click(page)
        page.evaluate("() => document.getElementById('MS').click()")
        time.sleep(0.8)
        page.evaluate(
            """() => { const $=window.jQuery; $(".ui-dialog:visible .ui-dialog-buttonset button").filter(function(){return /^\\s*yes\\s*$/i.test($(this).text());}).first().click(); }"""
        )
        time.sleep(0.3)
        next_click(page)
        # About You
        page.fill("#FirstName", "Test")
        page.fill("#LastName", "Applicant")
        page.evaluate(
            """() => {
          document.getElementById('includeBenefit1').click();
          document.getElementById('mm').value='01';
          document.getElementById('dd').value='15';
          document.getElementById('yy').value='1950';
          ['mm','dd','yy'].forEach(id=>document.getElementById(id).dispatchEvent(new Event('change',{bubbles:true})));
          const ms=document.getElementById('maritalStatus'); ms.value='6'; ms.dispatchEvent(new Event('change',{bubbles:true}));
          document.getElementById('sexCd1').click();
        }"""
        )
        next_click(page)
        print("ADDR PAGE", page.locator("h1").inner_text())

        page.evaluate(
            """() => {
          const set = (id,val) => {
            const el=document.getElementById(id); if(!el) return;
            el.value=val; el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true}));
          };
          set('homeAddrLine1','100 Test Street');
          set('homeCityName','Seattle');
          const st=document.getElementById('homeStateName');
          if (st) {
            for (const o of st.options) if (o.value==='WA' || /Washington/i.test(o.text)) { st.value=o.value; break; }
            st.dispatchEvent(new Event('change',{bubbles:true}));
          }
          set('HomeZipCd1','98101');
          const same=document.getElementById('MailingInd');
          if (same && !same.checked) same.click();
          document.getElementById('dataModified').value='Y';
          return {
            home1: document.getElementById('homeAddrLine1').value,
            city: document.getElementById('homeCityName').value,
            state: document.getElementById('homeStateName').value,
            zip: document.getElementById('HomeZipCd1').value,
            same: document.getElementById('MailingInd').checked,
            mail1: document.getElementById('mailingAddrLine1').value,
          };
        }"""
        )
        vals = page.evaluate(
            """() => ({
            home1: document.getElementById('homeAddrLine1').value,
            city: document.getElementById('homeCityName').value,
            state: document.getElementById('homeStateName').value,
            zip: document.getElementById('HomeZipCd1').value,
            same: document.getElementById('MailingInd').checked,
            mail1: document.getElementById('mailingAddrLine1').value,
            mailCity: document.getElementById('mailingCityName').value,
            mailZip: document.getElementById('mailingZipCd1').value,
          })"""
        )
        print("VALS", vals)

        ok = next_click(page)
        time.sleep(1)
        print("AFTER", page.locator("h1").inner_text() if page.locator("h1").count() else page.title())
        print(
            page.evaluate(
                """() => ({
          dialogs: (window.jQuery? window.jQuery('.ui-dialog:visible').map(function(){return {title:window.jQuery(this).find('.ui-dialog-title').text(), text:window.jQuery(this).text().slice(0,400), buttons:window.jQuery(this).find('button').map(function(){return window.jQuery(this).text().trim()}).get()}}).get():[]),
          errors: Array.from(document.querySelectorAll('.error,.errorText,.label-error,font[color=red]')).map(e=>e.innerText.trim()).filter(Boolean),
          bodySnippet: document.body.innerText.slice(0,800)
        })"""
            )
        )
        # if dialog, click accept / use address
        page.evaluate(
            """() => {
          const $=window.jQuery; if(!$) return;
          const btn=$('.ui-dialog:visible .ui-dialog-buttonset button').first();
          if(btn.length) btn.click();
        }"""
        )
        time.sleep(1)
        if page.locator("h1").count():
            print("FINAL H1", page.locator("h1").inner_text())
        browser.close()


if __name__ == "__main__":
    main()
