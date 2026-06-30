# Workday careers application playbook

Reference for `*.wd5.myworkdayjobs.com` external career sites (e.g. GDIT).
First validated on **General Dynamics IT Software Developer RQ222069-1** (June 2026).

## Tooling

Same CDP stack as UltiPro — see `ULTIPRO_PLAYBOOK.md`:

- `launch_chrome_cdp.sh` — Chrome CDP port 9222, profile `~/.cursor-job-chrome-profile` (macOS launches in background; automation skips `bring_to_front` unless `JOB_BROWSER_STEAL_FOCUS=1`)
- `job_browser.py open --apply-url URL` — open apply page in attached Chrome
- Playwright over CDP for forms (Cursor browser MCP cannot set files reliably)

## Per-job folder

```
resume/job-exports/{company-role}/
  resume.json, resume.md, resume-ats.pdf
  cover-letter.md, cover-letter-ats.pdf   # if needed
  job-posting.txt
  account-credentials.txt                 # email, password, apply URL, status
```

## Account creation

1. Apply URL → **Autofill with Resume** or **Apply Manually**
2. **Create Account** requires email verification before sign-in works
3. Password rules: 8+ chars, upper, lower, numeric, special
4. Save credentials to `account-credentials.txt` immediately

## Sign-in quirks

- Hidden submit button — click the overlay:
  `[data-automation-id='click_filter'][aria-label='Sign In']`
- Not `auth_signin_link` (header, hidden)

## Apply flow (8 steps typical)

| Step | Name | Notes |
|------|------|-------|
| 1 | Autofill with Resume | `input[type='file']` → `set_input_files`; click **Continue** via `pageFooterNextButton` |
| 2 | My Information | See field IDs below |
| 3 | My Experience | Resume parse may leave **Company** empty — fill manually. **Upload cover letter** when the job folder has `Cover Letter.pdf` (second `input[type='file']` or Attach/Cover Letter control — same as resume upload). |
| 4–5 | Application Questions | Often 2 pages; many dropdowns |
| 6 | Voluntary Disclosures | Ethnicity, veteran, terms checkbox |
| 7 | Self Identify | Disability form CC-305: name, date, checkbox |
| 8 | Review | Submit → `jobTasks/completed/application` |

Navigation button: `[data-automation-id='pageFooterNextButton']` (Save and Continue / Submit).

## My Information field IDs

Use `formField-*` wrappers, not `addressSection_*`:

| Field | automation-id | Input id |
|-------|---------------|----------|
| Address line 1 | `formField-addressLine1` | `#address--addressLine1` |
| Postal code | `formField-postalCode` | |
| County | `formField-regionSubdivision1` | `#address--regionSubdivision1` (text, not dropdown) |
| Phone type | `formField-phoneType` | `#phoneNumber--phoneType` |
| Phone number | `formField-phoneNumber` | |

Phone type options: open dropdown, pick by `get_by_role('option', name='Mobile')`.

## Dropdown pattern

Workday listboxes use `role="option"`, **not** `data-automation-id='promptOption'`.

```python
page.locator(f"[data-automation-id='{field_id}'] button").first.click()
page.wait_for_timeout(800)
page.get_by_role('option', name='Less than 10%').click()  # exact label
```

Questionnaire fields use opaque ids like `formField-5b78a94a6305100146e9e4cc0cc90007`.

## Common question gotchas

| Question | Wrong assumption | Correct |
|----------|------------------|---------|
| Willing to travel? | Yes/No | **Percentage band**: None, Less than 10%, 10-25%, … |
| Former GD employee? | No | Dropdown ends with **None** |
| Export control | Yes = US person | **Yes** = foreign-person group; US person → **No, I do not belong to any of the above groups** |
| LinkedIn URL | `linkedin.com/in/...` | Requires **`https://www.linkedin.com/in/...`** |
| Salary range | Single number | Dropdown band + optional text field `primaryQuestionnaire--{id}` |

## Application Questions text fields

Signature / salary text inputs:

```
#primaryQuestionnaire--5b78a94a6305100146e9e69a3d6d0006   # salary expectations
#primaryQuestionnaire--5b78a94a6305100146e9e8696f360000   # certification name
```

## Voluntary Disclosures

| Field | automation-id | Typical answer |
|-------|---------------|----------------|
| Gender | `formField-gender` | Male or I do not wish to disclose |
| Ethnicity | `formField-ethnicity` | `White (Not Hispanic or Latino) (United States of America)` |
| Veteran | `formField-veteranStatus` | `I am not a veteran` |
| Terms | `#termsAndConditions--acceptTermsAndAgreements` | checkbox |

## Self Identify (disability CC-305)

| Field | id |
|-------|-----|
| Name | `#selfIdentifiedDisabilityData--name` |
| Date | `#selfIdentifiedDisabilityData--dateSignedOn-dateSectionMonth-input` (+ Day, Year) |
| Disability | checkbox label `I do not want to answer` in `formField-disabilityStatus` |

## My Experience fixes after resume parse

Fill all `formField-companyName` inputs when empty. Typical order:

1. Independent
2. Caesars Entertainment, Inc.
3. Hoodoo Digital
4. Pluralsight
5. Adobe
6. Brigham Young University

LinkedIn: `formField-linkedInAccount` → value from `APPLICANT_LINKEDIN_URL` in `.env`

## Screening defaults (`applicant-profile.json`)

- Address: Ventura / 93001 / California / Ventura county
- Phone: use `APPLICANT_PHONE` from `.env`, Mobile
- Authorized to work: Yes; sponsorship: No
- Salary: user-specified per job (GDIT used $150k–$165k band + 160000 text)
- Travel: Less than 10% when remote with light travel

## Do-not-apply without permission

Trade Desk, Adobe, Netflix (user rule).

## Confirmation URL

Submitted applications land on:

`.../jobTasks/completed/application?source=...`

Update `account-credentials.txt` with status and confirmation URL.
