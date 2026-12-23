"""Checks for Email Everyone (BCC blast). Usage: python3 tools/e2e_email_everyone.py [BASE]
Does not need the host key. Helper logic is imported from the live admin page.
The modal is exercised with mock households via window.__HQ_TEST_ROWS (test-only)."""
import asyncio, os, sys, json, urllib.parse
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8644/"
SS = "screenshots"; os.makedirs(SS, exist_ok=True)
FAILS = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    (c or FAILS.append(m))

ROWS = [
    {"t": "tokAxxxxxxxxxxxxxxxxxxxx", "name": "The Alpha Family", "status": "yes", "emails": ["alpha@example.com", "ALPHA@example.com", "shared@example.com"]},
    {"t": "tokBxxxxxxxxxxxxxxxxxxxx", "name": "The Beta Family", "status": "maybe", "emails": ["beta@example.com", "shared@example.com"]},
    {"t": "tokCxxxxxxxxxxxxxxxxxxxx", "name": "The Gamma Family", "status": "no", "emails": ["gamma@example.com"]},
    {"t": "tokDxxxxxxxxxxxxxxxxxxxx", "name": "The Delta Family", "status": "none", "emails": []},
    {"t": "tokExxxxxxxxxxxxxxxxxxxx", "name": "The Epsilon Family", "status": "yes", "emails": ["not-an-email", "eps@example.com"]},
    {"t": "tokFxxxxxxxxxxxxxxxxxxxx", "name": "The Zeta Family", "status": "yes"},
]

CAP = """
HTMLAnchorElement.prototype.click = (o => function(){
  if (this.href.startsWith('mailto:')) { window.__mailto = this.href; return; }
  return o.call(this);
})(HTMLAnchorElement.prototype.click);
window.__opened = [];
window.open = (url) => { window.__opened.push(url); return null; };
"""

async def helpers(pg):
    return await pg.evaluate("""async (rows) => {
      const v = window.BUILD;
      const m = await import('./email.js?v=' + v);
      const all = m.collectBlast(rows, 'all');
      const yes = m.collectBlast(rows, 'yes');
      const maybe = m.collectBlast(rows, 'maybe');
      const no = m.collectBlast(rows, 'no');
      const none = m.collectBlast(rows, 'none');
      const gmail = m.blastGmailUrl(all.emails, 'Party update', 'See you at 5\\nBring cookies');
      const mailto = m.blastMailtoUrl(all.emails, 'Party update', 'See you at 5\\nBring cookies');
      const longBody = 'x'.repeat(2000);
      const long = m.blastUrlCheck(all.emails, 'Hi', longBody);
      const short = m.blastUrlCheck(all.emails, 'Hi', 'Hello');
      return { all, yes, maybe, no, none, gmail, mailto, long, short, list: m.emailListText(all.emails),
               mailtoSafe: m.MAILTO_SAFE_LEN, gmailSafe: m.GMAIL_SAFE_LEN };
    }""", ROWS)

async def boot(pg):
    await pg.goto(BASE + "admin.html"); await pg.wait_for_timeout(800)
    await pg.evaluate("(rows) => { window.__HQ_TEST_ROWS = rows; document.querySelector('#hq').hidden = false; }", ROWS)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1280, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
        await ctx.add_init_script(CAP)
        pg = await ctx.new_page(); errs = []
        pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "admin.html"); await pg.wait_for_timeout(800)
        ok(await pg.locator("#locked").is_visible(), "dashboard stays locked without host key")
        ok(await pg.locator("#emailEveryone").count() == 1, "Email Everyone button exists")
        ok(await pg.locator("#blastDlg").count() == 1, "Email Everyone dialog exists")
        ok(await pg.locator("#edEmails").count() == 1, "edit dialog still has emails field")
        ok(await pg.locator("#emailAll").count() == 1, "existing invite-all queue button remains")

        h = await helpers(pg)
        print("helpers:", json.dumps({k: h[k] for k in ("all", "yes", "maybe", "no", "none", "list")}, indent=2))
        ok(h["all"]["emails"] == ["alpha@example.com", "shared@example.com", "beta@example.com", "gamma@example.com", "eps@example.com"],
           "all: valid emails, case-insensitive dedupe, first spelling kept")
        ok(h["all"]["dupes"] == 2, "all: two duplicate addresses counted")
        ok(h["all"]["skippedInvalid"] == 1, "all: invalid stored address skipped")
        ok(sorted(m["name"] for m in h["all"]["missing"]) == ["The Delta Family", "The Zeta Family"], "all: missing-email households listed")
        ok(h["yes"]["emails"] == ["alpha@example.com", "shared@example.com", "eps@example.com"], "yes filter emails")
        ok([m["name"] for m in h["yes"]["missing"]] == ["The Zeta Family"], "yes filter missing")
        ok(h["maybe"]["emails"] == ["beta@example.com", "shared@example.com"], "maybe filter emails")
        ok(h["no"]["emails"] == ["gamma@example.com"], "no filter emails")
        ok(h["none"]["emails"] == [] and [m["name"] for m in h["none"]["missing"]] == ["The Delta Family"], "no-reply filter: missing only")
        ok(h["list"] == "alpha@example.com, shared@example.com, beta@example.com, gamma@example.com, eps@example.com", "copy list is comma-separated")

        g = urllib.parse.urlparse(h["gmail"]); gq = urllib.parse.parse_qs(g.query)
        ok(g.scheme == "https" and g.netloc == "mail.google.com" and g.path == "/mail/", "gmail url host/path")
        ok(gq.get("view") == ["cm"] and gq.get("fs") == ["1"], "gmail view=cm&fs=1")
        ok(gq.get("bcc") == [",".join(h["all"]["emails"])], "gmail bcc is the deduped list")
        ok(gq.get("su") == ["Party update"], "gmail subject")
        ok("See you at 5" in gq.get("body", [""])[0] and "Bring cookies" in gq.get("body", [""])[0], "gmail body")
        ok("to=" not in h["gmail"].lower(), "gmail url has no To= guest list")

        mu = urllib.parse.urlparse(h["mailto"]); mq = urllib.parse.parse_qs(mu.query)
        ok(h["mailto"].startswith("mailto:?bcc="), "mailto defaults to BCC with empty To")
        bcc = mq.get("bcc", [""])[0]
        joined = ",".join(h["all"]["emails"])
        ok(bcc == joined or bcc.replace("%40", "@") == joined, "mailto bcc is the deduped list: " + bcc)
        ok(mq.get("subject") == ["Party update"], "mailto subject")
        ok("Bring cookies" in mq.get("body", [""])[0], "mailto body")
        ok(h["short"]["mailtoTooLong"] is False and h["short"]["gmailTooLong"] is False, "short draft is within URL limits")
        ok(h["long"]["mailtoTooLong"] is True, "long body trips mailto safe length")
        ok(h["long"]["mailtoLen"] > h["mailtoSafe"], "mailto length reported")

        await boot(pg)
        await pg.click("#emailEveryone")
        await pg.wait_for_selector("#blastDlg[open]")
        ok(await pg.locator("#blastDlg").is_visible(), "Email Everyone opens the modal")
        ok("BCC" in await pg.inner_text("#blastDlg"), "modal explains BCC")
        ok(await pg.locator("#blastFilters button").count() == 5, "RSVP filters match dashboard states")
        counts = await pg.inner_text("#blastCounts")
        ok("5" in counts and "2" in counts, "all-with-email counts 5 emails / 2 missing: " + counts.replace("\n", " "))
        miss = await pg.inner_text("#blastMissing")
        ok("The Delta Family" in miss and "The Zeta Family" in miss, "missing-email households listed in the modal")
        await pg.click("#blastMissing button[data-t='tokDxxxxxxxxxxxxxxxxxxxx']")
        await pg.wait_for_selector("#editDlg[open]")
        ok(await pg.input_value("#edName") == "The Delta Family" and await pg.locator("#edEmails").is_visible(), "missing household opens Edit with emails field")
        await pg.click("#editForm button[value=cancel]")
        await pg.wait_for_timeout(200)
        preview = await pg.inner_text("#blastPreview")
        ok("alpha@example.com" in preview and "ALPHA@example.com" not in preview, "preview shows deduped BCC list")
        ok(not await pg.locator("#blastCopy").is_disabled(), "copy enabled when emails match")

        await pg.click("#blastFilters button[data-bf=yes]")
        counts = await pg.inner_text("#blastCounts")
        ok("3" in counts and "1" in counts, "Yes filter counts 3 emails / 1 missing: " + counts.replace("\n", " "))
        ok("The Zeta Family" in await pg.inner_text("#blastMissing"), "Yes filter lists Zeta as missing email")
        ok("beta@example.com" not in await pg.inner_text("#blastPreview"), "Yes filter excludes Maybe households")

        await pg.click("#blastFilters button[data-bf=none]")
        ok(await pg.locator("#blastCopy").is_disabled(), "No reply with no emails disables copy/send")
        ok("The Delta Family" in await pg.inner_text("#blastMissing"), "No reply lists Delta as missing email")

        await pg.click("#blastFilters button[data-bf=all]")
        await pg.fill("#blastSubject", "Party update")
        await pg.fill("#blastBody", "Doors open at 5.")
        await pg.screenshot(path=f"{SS}/email-everyone-desktop.png")

        await pg.click("#blastCopy")
        await pg.wait_for_timeout(200)
        clip = await pg.evaluate("navigator.clipboard.readText()")
        print("clipboard:", clip)
        ok(sorted(clip.split(", ")) == sorted(h["all"]["emails"]), "copy writes comma-separated emails")
        ok("Copied!" in await pg.inner_text("#blastCopy"), "copy button shows visual feedback")

        await pg.click("#blastMail")
        mt = await pg.evaluate("window.__mailto")
        ok(mt and mt.startswith("mailto:?bcc="), "Open in Mail App uses BCC mailto")
        mq2 = urllib.parse.parse_qs(urllib.parse.urlparse(mt).query)
        ok(mq2.get("subject") == ["Party update"] and "Doors open at 5." in mq2.get("body", [""])[0], "mailto carries drafted subject/body")

        await pg.click("#blastGmail")
        opened = await pg.evaluate("window.__opened")
        ok(opened and opened[-1].startswith("https://mail.google.com/mail/?view=cm&fs=1&bcc="), "Open in Gmail uses compose URL")
        gq2 = urllib.parse.parse_qs(urllib.parse.urlparse(opened[-1]).query)
        ok(gq2.get("su") == ["Party update"] and gq2.get("body") == ["Doors open at 5."], "Gmail carries drafted subject/body")
        ok("alpha@example.com" in (gq2.get("bcc") or [""])[0], "Gmail BCC has guest emails")

        await pg.fill("#blastBody", "x" * 2000)
        await pg.wait_for_timeout(100)
        warn = await pg.inner_text("#blastWarn")
        ok("too long" in warn.lower() and await pg.locator("#blastMail").is_disabled(), "long body warns and disables mailto")
        ok(not await pg.locator("#blastCopy").is_disabled(), "copy stays available when the draft is too long")
        await pg.screenshot(path=f"{SS}/email-everyone-too-long.png")

        await pg.click("#blastForm button[value=cancel]")
        await pg.wait_for_timeout(200)
        ok(not await pg.locator("#blastDlg").evaluate("e => e.open"), "Close dismisses the modal")

        await pg.click("#emailEveryoneList")
        await pg.wait_for_selector("#blastDlg[open]")
        ok(await pg.locator("#blastDlg").is_visible(), "guest-list Email Everyone button also opens the modal")
        await pg.click("#blastForm button[value=cancel]")

        ok(await pg.locator("#editDlg #edEmails").count() == 1, "edit emails textarea still present")
        ok(await pg.locator("#editDlg #edStatus").count() == 1, "edit RSVP controls still present")
        ok(await pg.locator("#addEmails").count() == 1, "add-household emails field still present")

        mob = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        await mob.add_init_script(CAP)
        mp = await mob.new_page()
        await boot(mp)
        await mp.locator("#emailEveryone").scroll_into_view_if_needed()
        await mp.screenshot(path=f"{SS}/email-everyone-mobile-cta.png")
        await mp.click("#emailEveryone"); await mp.wait_for_selector("#blastDlg[open]")
        box = await mp.locator("#blastDlg").bounding_box()
        ok(box and box["width"] <= 390, f"mobile modal fits viewport ({box and round(box['width'])}px)")
        await mp.screenshot(path=f"{SS}/email-everyone-mobile.png")
        await mob.close()

        bad = [e for e in errs if "favicon" not in e.lower()]
        ok(not bad, "no console errors " + str(bad[:4]))
        await b.close()
    print("FAILS:", FAILS)
    sys.exit(1 if FAILS else 0)

asyncio.run(main())
