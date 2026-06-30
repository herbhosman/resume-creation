# Paylocity recruiting (`2000recruiting.paylocity.com`)

## Apply URL pattern

From LinkedIn **Apply on company website** (decode `safety/go` wrapper):

`https://2000recruiting.paylocity.com/Recruiting/Jobs/Details/{jobId}` → click **Apply** → `/Recruiting/Jobs/Apply/{jobId}`

## Materials

Upload **`Resume.pdf`** and **`Cover Letter.pdf`** (Teal-style from `generate_teal_pdf.py` / `generate_teal_cover_pdf.py`).

## Step 1 — Information (4 steps total)

- Field IDs use dots: select with `[id="info.firstName"]` (**not** `#info.firstName` — CSS treats that as id+class).
- **State**: click `#public-site-address-us-state-select-wrapper`, then `#public-site-address-us-state-select-row-5` (title `CA`) or `[title='CA']`.
- **Start date**: `info.dateAvailableToStart` is `type=date` → `2026-07-01`.
- **Comboboxes** (`role=combobox` divs): `info.smsOptedIn`, `info.haveYouWorkedWithUsBefore`, `educationHistory.didYouGraduate.0` — open and pick from `{id}__listbox [role=option]`.
- **Education required**: `educationHistory.name.0`, `educationHistory.areaOfStudy.0`, graduate Yes/No.
- **Address**: street, city, county, and zip from `config/applicant-profile.json` → `address`
- Resume autofill populates work history from PDF; check **Currently Working Here** on current role.

## Step 2 — Additional questions (typical)

| Question | Answer |
|----------|--------|
| Previously interviewed | No |
| Sponsorship required | No |
| Non-compete | No |
| High school diploma | Yes |
| Leader notified | N/A - not a current employee |
| Paylocity tenure / role tenure / other interviews | `N/A` in textareas |

Radio `name` attrs look like `multiQuestionAnswer6251` (IDs vary per posting).

## Step 3 — Optional identity

Optional; leave defaults or prefer not to answer. **Next** to continue.

## Step 4 — Review & Submit

Confirm `Resume.pdf`, `Cover Letter.pdf`, salary, work history, screening answers.

**Required before Submit:**

| Field | Answer |
|-------|--------|
| `acknowledgements.authorizedToWorkInUs` (combobox) | **Yes** |
| `#applyAcknowledgement` checkbox | checked |

Success URL: `/Recruiting/Jobs/Success/{jobId}`

## Automation

`paylocity.py` — `fill_step1()`, `set_state()`, `click_next()`.

```bash
cd resume-creation
.venv/bin/python job_browser.py open --apply-url "https://2000recruiting.paylocity.com/Recruiting/Jobs/Apply/44457"
```
