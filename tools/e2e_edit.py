"""E2E for host editing of RSVP responses from the dashboard. Usage: ADMIN_KEY=... python tools/e2e_edit.py [BASE]
Creates a temporary TEST household, edits it through the dialog, checks the stored invite doc, then deletes it."""
import asyncio, sys, os
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8643/"
KEY = os.environ["ADMIN_KEY"]
SS = "screenshots"; os.makedirs(SS, exist_ok=True)
TEST = "TEST – Edit Dialog Family"; RENAMED = "TEST – Edit Dialog Renamed"
FAILS = []
def ok(c, m): print(("PASS " if c else "FAIL ") + m); (c or FAILS.append(m))
async def names(pg): return await pg.eval_on_selector_all("#rows tr[data-t] td:first-child b", "els=>els.map(e=>e.textContent)")
async def getinv(pg, t):
    return await pg.evaluate("""async (t)=>{const {db}=await import('./shared.js?v='+window.BUILD);
      const fs=await import('https://www.gstatic.com/firebasejs/11.0.2/firebase-firestore.js');
      const s=await fs.getDoc(fs.doc(db,'invites',t)); const d=s.data(); return {status:d.status,adults:d.adults,kids:d.kids,note:d.note,name:d.name,hasUpdated:!!d.updatedAt}}""", t)
async def edit(pg, name, status=None, adults=None, kids=None, note=None, newname=None):
    r = pg.locator("#rows tr[data-t]", has=pg.locator("b", has_text=name))
    await r.locator("button[data-a=edit]").click(); await pg.wait_for_selector("#editDlg[open]")
    if newname is not None: await pg.fill("#edName", newname)
    if status: await pg.select_option("#edStatus", status)
    if adults is not None: await pg.fill("#edAdults", str(adults))
    if kids is not None: await pg.fill("#edKids", str(kids))
    if note is not None: await pg.fill("#edNote", note)
async def save(pg): await pg.click("#edSave"); await pg.wait_for_timeout(1800)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); errs = []
        ctx = await b.new_context(viewport={"width": 1280, "height": 900})
        pg = await ctx.new_page(); pg.on("console", lambda m: m.type == "error" and errs.append(m.text)); pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await pg.goto(BASE + "admin.html#k=" + KEY); await pg.wait_for_selector("#hq:not([hidden])", timeout=20000); await pg.wait_for_timeout(2000)
        for n in await names(pg):
            if n in (TEST, RENAMED): await pg.locator("#rows tr[data-t]", has=pg.locator("b", has_text=n)).locator("button[data-a=del]").click(); await pg.wait_for_timeout(1500)
        ok(await pg.locator("button[data-a=edit]").first.is_visible(), "Edit button visible on rows")
        await pg.fill("#addName", TEST); await pg.click("#addForm button[type=submit]"); await pg.wait_for_selector("#addMsg.ok", timeout=15000); await pg.wait_for_timeout(1500)
        r = pg.locator("#rows tr[data-t]", has=pg.locator("b", has_text=TEST)); tok = await r.get_attribute("data-t")
        tile = lambda lbl: pg.locator(".tile", has=pg.locator("span", has_text=lbl)).locator("b")
        try:
            base_yes = int(await tile("yes").first.inner_text()); base_kids = int(await tile("kids").inner_text())
            # none -> yes
            await edit(pg, TEST, status="yes"); ok(await pg.input_value("#edAdults") == "2", "switching to Yes defaults to 2 adults")
            await pg.fill("#edAdults", "3"); await pg.fill("#edKids", "2"); await pg.fill("#edNote", "Edited by host: bringing cookies")
            await pg.screenshot(path=f"{SS}/edit-dialog.png"); await save(pg)
            inv = await getinv(pg, tok); print(inv)
            ok(inv["status"] == "yes" and inv["adults"] == 3 and inv["kids"] == 2 and inv["note"] == "Edited by host: bringing cookies" and inv["hasUpdated"], "yes/3/2/note saved to invite doc")
            ok(int(await tile("kids").inner_text()) == base_kids + 2, "kids tile updated live")
            ok("Yes" in await r.inner_text() and "cookies" in await r.inner_text(), "row shows new answer + note")
            # validation: yes with 0/0
            await edit(pg, TEST, adults=0, kids=0); await pg.click("#edSave"); await pg.wait_for_timeout(500)
            ok(await pg.locator("#edRsvpErr").is_visible() and await pg.is_visible("#editDlg"), "Yes with 0 people blocked")
            await pg.click("#editForm button[value=cancel]"); await pg.wait_for_timeout(300)
            ok((await getinv(pg, tok))["adults"] == 3, "cancel changes nothing")
            # yes -> maybe + rename
            await edit(pg, TEST, status="maybe", newname=RENAMED, adults=1, kids=0); await save(pg)
            inv = await getinv(pg, tok); ok(inv["status"] == "maybe" and inv["adults"] == 1 and inv["kids"] == 0 and inv["name"] == RENAMED, "maybe + rename saved")
            # maybe -> no : counts zeroed, note kept
            await edit(pg, RENAMED, status="no"); ok(await pg.is_disabled("#edAdults"), "counts disabled for No"); await save(pg)
            inv = await getinv(pg, tok); ok(inv["status"] == "no" and inv["adults"] == 0 and inv["kids"] == 0, "no zeroes counts")
            # back to none
            await edit(pg, RENAMED, status="none", note=""); await save(pg)
            inv = await getinv(pg, tok); ok(inv["status"] == "none" and inv["note"] == "", "back to no reply")
            ok(int(await tile("yes").first.inner_text()) == base_yes, "yes tile back to baseline")
            # guest-side still works: guest updates own RSVP and can't touch others via rules
            gp = await ctx.new_page(); await gp.goto(BASE + "#t=" + tok); await gp.wait_for_timeout(2500)
            ok(await gp.locator("#rsvp").count() > 0, "guest invite link still loads")
            # mobile screenshot
            await pg.set_viewport_size({"width": 390, "height": 760}); await edit(pg, RENAMED, status="yes", note="mobile check"); await pg.wait_for_timeout(400)
            await pg.screenshot(path=f"{SS}/edit-dialog-mobile.png"); await pg.click("#editForm button[value=cancel]")
            await pg.screenshot(path=f"{SS}/rows-mobile.png")
        finally:
            await pg.set_viewport_size({"width": 1280, "height": 900})
            for n in await names(pg):
                if n in (TEST, RENAMED): await pg.locator("#rows tr[data-t]", has=pg.locator("b", has_text=n)).locator("button[data-a=del]").click(); await pg.wait_for_timeout(1500)
            ok(not any(n in (TEST, RENAMED) for n in await names(pg)), "test household cleaned up")
        bad = [e for e in errs if "favicon" not in e]; ok(not bad, f"no console errors {bad[:3]}")
        await b.close()
    print("FAILS:", FAILS); sys.exit(1 if FAILS else 0)
asyncio.run(main())
