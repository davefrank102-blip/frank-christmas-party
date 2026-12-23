# Frank Family Christmas Eve Party 🎄

Custom invite + RSVP tracker. Static site on GitHub Pages (`docs/` on `main`), data in Firebase Firestore (project `frank-xmas-2026`).

- **Guest invite:** `https://davefrank102-blip.github.io/frank-christmas-party/#t=<guest-token>`
- **Host dashboard:** `https://davefrank102-blip.github.io/frank-christmas-party/admin.html#k=<host-key>` — the host key is secret (not in this repo).

## Change party details / address
Edit `docs/config.js` → `PARTY.address` (replace `"TBD"`). Everything else (title, times, RSVP-by text) is in the same object. Commit + push; Pages updates in ~1 minute.

## Add photos
1. Put JPG/PNGs in `docs/images/photos/` (landscape ~1200×900 looks best).
2. List them in `docs/images/photos/photos.json`: `[{"file":"house.jpg","caption":"Our house"}, …]` and remove the `placeholder-*` entries.

## Add Elf Dance faces
1. Drop face photos into `tools/faces_src/` named after the person (`Grandma.jpg` → label "Grandma"). This folder is git-ignored.
2. `python3 -m venv .venv && .venv/bin/pip install -r tools/requirements.txt` (once)
3. `.venv/bin/python tools/make_faces.py tools/faces_src --replace` (`--all` = every face in group photos)
   → round PNG cut-outs land in `docs/images/faces/` and `faces.json` is updated. Up to 12 elves show.

## Guests
Add / rename / remove households and copy their personal links from the dashboard.
**✏️ Edit** on each row edits the household name, emails, memo **and the RSVP itself** (answer Yes/Maybe/No/No reply, adults, kids, note). It writes the same `invites/{token}` fields the guest form does, so no rules change was needed; guests still can only reach their own doc by token. Test: `ADMIN_KEY=… .venv/bin/python tools/e2e_edit.py [BASE]`. Links are 24-char random tokens.

## Security model
- `invites/{token}`: anyone can GET a doc only by knowing its token; LIST is denied. Guests can change only status/adults/kids/note (validated), nothing else.
- `hosts/<host-key>/guests/{token}`: host index; the host key is hard-coded into the deployed rules (template: `firestore.rules.tmpl`, real key is substituted at deploy time and never committed).
- Deploy rules: `sed "s/__ADMIN__/$(cat .admin_secret)/g" firestore.rules.tmpl > firestore.rules && firebase deploy --only firestore:rules --project frank-xmas-2026`

## Publishing changes
Run `python3 tools/bump_version.py` before every commit/push. It stamps a build id onto every JS/CSS/JSON/image URL (cache-busting) and writes `docs/version.json`; pages that loaded a stale cached copy refresh themselves once.

## Elf dances
Tap an elf for a random dance. Poses live in `tools/gen_dances.py` (readable pose tables) -> run `python3 tools/gen_dances.py` to regenerate `docs/dances.css` + `docs/dances.js`.

## Emailing invites
- Each household can have up to 10 email addresses (add form, ✏️ edit, or "📋 Add many at once": `The Smiths: john@x.com, jane@y.com`, one household per line).
  Emails are stored only on the host-side record (`hosts/<host-key>/guests/{token}`), never in the public `invites/{token}` doc.
- **✉️ Email invite** copies a rich HTML e-mail (picture + RSVP button + details) to the clipboard and opens a new e-mail to that household's addresses with a plain-text version (mailto can't carry pictures, so paste over the body). **⬇ .eml** downloads a draft (`X-Unsent: 1`, picture inline) that opens as an editable draft in Outlook / Apple Mail on a computer.
  Either one marks the household "Emailed". **✉️ Email all not-yet-emailed** walks through the rest one tap at a time.
- **✉️ Email Everyone** opens a BCC blast for last-minute updates or reminders. Filter by RSVP (All with email / Yes / Maybe / No / No reply), see who is missing an address (tap a name to add one in ✏️ Edit), then **Open in Gmail**, **Open in Mail App**, or **Copy Email List**. Addresses are de-duplicated; if the mailto/Gmail link would be too long, the dashboard asks you to copy the list instead.
- Invite picture: `docs/images/invite-card.jpg` (also the link-preview image) — rebuild with `.venv/bin/python tools/make_invite_card.py`.
- Test: `.venv/bin/python tools/e2e_email.py [BASE]` (adds and deletes temporary TEST households).
