# Everyday use

This page walks through one complete form fill. The short version: open the
form, click the micro pen icon, review the plan, apply it, then submit the form
yourself.

## Before you start

- `micro-pen serve` is running in a terminal.
- The extension panel shows a green status dot.
- Your `profile.md` has the facts you want to use.
- The form is open in a normal `http` or `https` tab.

If the dot is not green, open **Settings** and check the token and port. The
daemon prints both when it starts.

## The panel

The side panel (Chrome) or sidebar (Firefox) has four parts:

1. **Status dot and Settings** at the top.
2. **Conversation** in the middle.
3. **Fill this page** button above the composer.
4. **Ask micro pen** input at the bottom.

The panel works on one tab at a time. Click the micro pen toolbar icon on the
tab you want to fill. If you switch tabs, click the icon again on the new tab.

## Fill a form

1. Open the form in the browser.
2. Click the micro pen toolbar icon.
3. Click **Fill this page**.
4. micro pen reads the visible fields and sends a snapshot to the local daemon.
5. The daemon matches fields to your profile and returns a plan.
6. A **Review** card appears in the panel.

Reading a page is a local operation. The page snapshot contains field labels,
input types, dropdown options and current field values, not the page's full text
or your browsing history.

## Review the plan

Each row shows:

- the form field's label;
- the value micro pen proposes;
- the profile key it used, and a confidence percentage;
- badges such as **medium**, **high** or **confirm**.

Rows are ticked by default, except high-sensitivity rows. **High-sensitivity
rows start unticked** and show a **confirm** badge. Tick one only when you want
that fact used on this page, this time. Applying the plan is your confirmation.

Click any row's text to tick or untick it. The button at the bottom shows how
many values will be applied. Nothing is written to the page until you click
that button.

Common reasons a row is not proposed:

| Reason | Meaning |
| --- | --- |
| "I could not match this field" | The label is unfamiliar or ambiguous |
| "Your profile has no value for..." | The field was recognised, but the fact is empty |
| "None of the dropdown options matches..." | The site does not offer a truthful option |
| "Consent must be given by you" | The field is a consent control |
| "Checkboxes always need your decision" | micro pen never ticks checkboxes |
| "Blocked for safety" | Password, payment or identity-number field |
| "File uploads are not supported yet" | Uploads arrive in a later stage |

The **Needs your input** section lists these fields so you can fill them
yourself.

## Apply and check

Click **Apply N**. micro pen then:

1. writes each chosen value into the page;
2. dispatches normal `input` and `change` events so the site notices;
3. reads the fields back and verifies what stuck;
4. reports how many values were filled and which ones need a second look;
5. takes a screenshot of the visible tab;
6. saves the screenshot and an audit record locally.

If the site rejects a value, the panel names the field. Correct it on the page
yourself. micro pen never retries with a guessed value.

After applying, inspect the whole form. Some sites have extra validation,
conditional questions or a second page. Fill those yourself. Then click the
site's submit button yourself.

**micro pen never submits a form.**

## The screenshot and audit record

The screenshot is captured after applying, not after you submit. It is stored
in your data folder under `screenshots/`. The audit database stores the page
origin, field keys, proposed values (redacted for high sensitivity),
verification results and timestamps.

Values for high-sensitivity fields and `confirm: each_use` facts are redacted
from the audit database. Values for low- and medium-sensitivity fields may be
stored so you can understand what was filled. The profile file remains the source of truth.

## Chat commands

The stage-1 panel has a deterministic assistant. It does not send your message
to a model or to the internet. It understands a small set of topics:

| Try | Reply |
| --- | --- |
| `help` | What the assistant can do |
| `status` | Profile path, schema, fact count, name and email |
| `profile` | Profile summary and sections |
| `privacy` | Where data is stored and the safety rules |
| `how do I fill a form?` | Step-by-step instructions |
| `screenshot` | What happens after applying |
| `permissions` | Folder access status (stage 2) |

Free-form conversation arrives with the local model in stage 2. Until then,
unknown messages get a short explanation.

## Using the demo profile

To try the workflow without personal data:

```bash
micro-pen init --demo --force
```

This replaces `profile.md` with fictional data. The demo includes a first,
middle and last name, contact details, an address, a job and an "About me"
paragraph. Use `micro-pen init --force` to return to the blank template, or
restore your backup.

## Turning it off

Stop the daemon with `Ctrl+C` in its terminal. The extension can stay installed;
it will show an offline status until the daemon is started again.

To remove all local data, stop the daemon and delete the data folder shown by
`micro-pen doctor`. This deletes your profile, audit history and screenshots.
There is no cloud copy to delete.

## Common questions

**Does it fill every field?** No. It fills only fields it can match to a fact
you have. Unknown fields, checkboxes, passwords, payment data, consent and file
uploads are left to you.

**Can I edit a value in the review card?** Not yet. Untick it, apply the rest,
and type the value yourself. Editable review values are a later improvement.

**Does it remember this site?** Stage 1 does not store per-site field maps. It
re-reads the page each time. Site memory is a later stage.

**What if the form changes after I click Fill?** Use **Fill this page** again to
get a fresh snapshot and plan.

**Can I use more than one browser at once?** Yes, but each panel needs the same
token and port. The daemon accepts multiple local connections.

Next: [profile format](profile.md) or [privacy](privacy.md).
