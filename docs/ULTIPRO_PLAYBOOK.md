# UKG UltiPro application playbook

Reference for `recruiting.ultipro.com` and `signin-us.ultipro.com` job applications.
First validated on **OneStream Software Engineer I** (June 2026).

## Tooling (in `resume-creation/`)

| File | Purpose |
|------|---------|
| `launch_chrome_cdp.sh` | Start Chrome with CDP on port 9222 (`~/.cursor-job-chrome-profile`); macOS background launch |
| `cdp_focus.py` | `focus_page(page)` — only activates Chrome when `JOB_BROWSER_STEAL_FOCUS=1` |
| `job_browser.py` | Login, open apply URL, upload one file |
| `playwright_upload.py` | Upload by button label or file-input index |
| `cdp_upload.sh` | One-command resume upload |
| `ultipro.py` | UKG-specific fill/submit helpers |
| `ultipro_apply.py` | End-to-end apply CLI |
| `complete_application.py` | Legacy wrapper (calls `ultipro.py`) |
| `applicant-profile.json` | Shared address, screening answers, EEO prefs |

## Per-job folder layout

```
resume/job-exports/{company-role}/
  resume.json
  resume-ats.pdf
  cover-letter.md          # optional
  cover-letter-ats.pdf     # optional
  account-credentials.txt  # email, password, apply URL, requisition id
```

`account-credentials.txt` format:

```
Email: you@example.com
Password: ...
URL: https://recruiting.ultipro.com/.../OpportunityApply?opportunityId=...
```

## Standard flow

```bash
cd resume-creation

# 1) Chrome (once per session)
bash launch_chrome_cdp.sh

# 2) Login + open apply page + upload resume (first visit)
.venv/bin/python job_browser.py upload \
  --apply-url "APPLY_URL" \
  --button "Upload Resume" \
  --file resume/job-exports/COMPANY/resume-ats.pdf \
  --password-file resume/job-exports/COMPANY/account-credentials.txt

# 3) Full apply (contact, cover letter, questions, submit)
.venv/bin/python ultipro_apply.py \
  --job-dir resume/job-exports/COMPANY \
  --password-file resume/job-exports/COMPANY/account-credentials.txt
```

## URL patterns

| Step | URL |
|------|-----|
| Job detail | `.../OpportunityDetail?opportunityId=UUID` |
| Apply form | `.../OpportunityApply?opportunityId=UUID` |
| Login | `signin-us.ultipro.com/u/login?...` |
| Success | `.../OpportunityApply/ApplicationSubmitted?applicationId=UUID` |

Tenant slug is in the path, e.g. `ONE1018ONSO` for OneStream.

## Login (Auth0)

- Email field: `input[name='username']` (not `type=email`)
- Password: `input[type='password']`
- Submit: button text `Sign in`

Session persists in `~/.cursor-job-chrome-profile`.

## File uploads

| Asset | Where | How |
|-------|-------|-----|
| Resume | Top of form | Button **Upload Resume** or `input[type=file]` index **0** |
| Cover letter | Documents section | `input[type=file]` index **1** |

Playwright sets hidden file inputs directly (no OS picker). After upload, set document type dropdowns to **Resume** / **Cover Letter** when present.

## Critical popup (easy to miss)

After document changes:

> **You've made changes to your documents. Would you like to save these changes to your presence?**

Click **Yes** (`ukg-button`) before **Submit**. Implemented in `ultipro.dismiss_document_save_modal()`.

Without this, the form looks complete but will not submit.

## DOM quirks

### Duplicate hidden + visible controls

UltiPro renders **two** copies of many inputs (responsive layout). Hidden copies still exist in the DOM.

**Always use the visible copy:**

- `.first` on locators after scrolling the section into view, or
- check `locator.nth(i).is_visible()`, or
- `visible_locator()` in `ultipro.py`

Confirmed duplicates: `address-line1-textbox`, `city-textbox`, `postal-code-textbox`, `select#Country`, `select#State`.

### Knockout.js binding

`<select>` elements are often hidden. Prefer:

1. `select_option` on the **visible** `select#Country` / `select#State`
2. If that fails, `evaluate()` to set `option.value` and dispatch `change`

For text fields, `.fill()` on the **visible** `[data-automation='...']` input works when Knockout `value:` bindings are wired.

### Contact section selectors

| Field | Selector |
|-------|----------|
| Country | `#ApplyContactSection select#Country` (visible) |
| State | `#ApplyContactSection select#State` (visible, after country) |
| Address 1 | `[data-automation='address-line1-textbox']` |
| City | `[data-automation='city-textbox']` |
| Zip | `[data-automation='postal-code-textbox']` |
| Title | `select#Prefix` (Mr., Ms., etc.) |

Set country first; state dropdown populates asynchronously (~800ms wait).

## Form steps

Some tenants use **Save and continue** before the Questions section appears. Others show everything on one long page.

Detect questions with: `"over the age of 18" in page text`.

## Screening questions

Multiple-choice groups: `[aria-labelledby='MultipleChoiceQuestionN']`

| N | Typical question |
|---|------------------|
| 0 | Over 18 |
| 1 | Non-compete |
| 3 | Authorized to work |
| 4 | Sponsorship |
| 5 | Military / government employment |
| 6 | Previously employed by company |
| 8 | Certification / I agree |

Set radios via `input[type=radio]` index (0=Yes, 1=No) and dispatch `change`.

Other fields:

- **How did you hear**: `select` containing option `LinkedIn`
- **Referred by employee**: radio in form-group near that label
- **Related to employee**: text field (use `no` if none)
- **Salary**: text field
- **Start date**: three inputs near "When can you start" (often pre-filled)

## EEO / disability

| Field | ID / notes |
|-------|------------|
| Gender | `select#Gender` |
| Hispanic origin | `select#HispanicOrigin` |
| Race | `select#EthnicOrigin` |
| Veteran | `select#USFederalContractor` |
| Decline checkboxes | labels contain `I decline to say` |
| Disability | radios; often **I do not want to answer** |
| Signature name | label **Your Name** on disability form |

Some tenants also require **Behaviors** / **Motivations** dropdowns:

- `What is your work style`
- `What gets you out of bed`

## Submit button

**Not** a normal `role=button`. Use:

- `ukg-button` with text `Submit`, or
- `[data-automation*='submit']`

**Save and continue** is a separate native `button` role.

## Success check

- URL contains `ApplicationSubmitted`
- Body contains `Thank you! Your application was submitted.`

## Debugging

```bash
# List upload controls
.venv/bin/python playwright_upload.py --cdp http://127.0.0.1:9222 \
  --page-url ultipro.com --list-uploads

# Screenshot current tab
.venv/bin/python -c "
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    page = p.chromium.connect_over_cdp('http://127.0.0.1:9222').contexts[0].pages[0]
    page.screenshot(path='debug.png', full_page=True)
"
```

If stuck, screenshot and look for:

1. Document save modal
2. Validation errors under Contact (hidden duplicate fields empty)
3. Empty EEO dropdowns
4. Document type still `Choose...`

## `applicant-profile.json`

Edit once, reuse across UltiPro apps:

- `address` (line1 can be city if no street on resume)
- `how_did_you_hear`, `salary_expectation`, `start_date`
- `screening` yes/no answers
- `eeo` (decline_all, disability answer, work_style, motivation)
- `basics.name` for disability signature field

## Agent checklist (next UltiPro job)

1. Create/update job folder + `resume-ats.pdf` + `account-credentials.txt`
2. `launch_chrome_cdp.sh`
3. `ultipro_apply.py --job-dir ...` (or step through `job_browser.py` then `ultipro_apply.py --skip-login`)
4. On failure: screenshot, check modal + visible vs hidden fields
5. Confirm `ApplicationSubmitted` URL
