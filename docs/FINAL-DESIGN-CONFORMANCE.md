# Final design conformance

## Implementation map

| Screen | Route and implementation | Evidence planned |
|---|---|---|
| 01 Home | `/`, home and base templates | Two public links, header tour, private entry |
| 02 Admissions | `/guide` and its topic URLs, guide template | Index-to-detail clicks and official sources |
| 03 Financial Aid | `/financial-aid`, aid templates | Eight question destinations and direct URLs |
| 04 Cost | Financial Aid cost topic | Arc clicks, keyboard legends, both selected states |
| 05 Funding | Aid offer topic | Bill equation and separate work-study selection |
| 06 Arrival | Aid arrival topic | Nine budget tiles and disclosure details |
| 07 Document practice | Translation reference | Fictional original, English and interactive annotations |
| 08 Resource Center | Tools view, catalog search and Quick View | Four categories, directory search and card fallback |
| 09 Deadlines and Help | Existing public routes | Official sources and independent tour entry |
| 10 Tour | Header and session-scoped state | Real target clicks, route transitions, keyboard and cleanup |
| 11 Sign-in and cabinet | Existing auth and records routes | Mocked OAuth and Drive regression, screenshots |

Closed calculations teach where money goes without determining anyone's aid.
Families choose topics and reveal explanations at their own pace. The tour
uses real controls and keeps its state for the browser tab. The cabinet keeps
private records in the user's existing Drive.

## Results and release gates

Results here refer to the local candidate. All Google exchanges and Drive
mutations in the automated suites use fictional accounts and files.

| Screen | Local conformance | Evidence and differences from the handoff |
|---|---|---|
| 01 Home | Pass | Full name, charcoal hero, two direct guide cards, and a quieter private entry. The illustrated skyline and mock logo were omitted. |
| 02 Admissions | Pass | Selecting a verified question opens a standalone answer with official sources and one Topics return. No duplicate default answer, sidebar, or sequence. |
| 03 Financial Aid | Pass | Eight question links, focused destinations, preserved explanations and legacy redirects. |
| 04 Cost donut | Pass | The two arcs use the $54,000 and $5,600 proportions of $59,600. Click and touch on the arcs and keyboard use of the equivalent legend update a single explanation. |
| 05 Funding | Pass | Selectable scholarship, loan, contribution, and wages explanations. The bill uses the published sample arithmetic. Work-study sits outside the bill. |
| 06 Arrival | Pass | Nine pictogram disclosures, one global caveat, a clearly illustrative phone range, and dated official guidance where used. No total or assumed add-on budget. |
| 07 Document practice | Pass | The fictional original and English excerpt stay side by side. Native expandable annotations are usable without JavaScript. |
| 08 Resource Center | Pass | Four category entrances, scoped search and cross-category search, three featured cards, all 32 ATLAS links, and Quick View with direct-link fallback. Neutral icons replace unapproved marks. |
| 09 Deadlines and Help | Pass | Sourced month and day, direct contacts, and the fictional cabinet example. The updated Regular Decision I date is January 12 on both official tables. |
| 10 Cross-route tour | Pass | Native popover with a clickable spotlight and tab-scoped progression. Tested route changes, refresh, Previous, Restart, Skip, Escape, Finish, and focus restoration. Browsers without the native popover API retain the ordinary guide links and Help. |
| 11 Sign-in and cabinet | Pass with mocks | Existing sign-in, separate consent, bundle pairing, reporting history, comparison, isolation, unlink and trash. The live account and Drive gates below remain open. |

### Before production

- Verify hosted Google OAuth configuration, first-time and returning accounts,
  cancellation, session cookies and callback log redaction, grant expiry,
  reconnect, account separation, and Render restart behavior. Use fictional
  originals and translations only.
- Resolve retention of deleted text in Drive snapshots and orphan files from
  interrupted uploads before collecting sensitive records. The existing Drive
  marker, cabinet schema, callback and OAuth protections were preserved.
- Reconfirm current cohort loan terms, outside-award treatment, exact document
  requests, and the mechanism for reopening submitted sections with Minerva.
  The guides describe dated examples. No public link for the standalone
  External Scholarship Policy was confirmed.
- Obtain owner approval of screenshots, copy, and tour. Physical-device and
  screen-reader observation remain open. The browser checks used Chrome with
  emulated viewports, keyboard and touch events.

The supplied PDFs and mockup art stayed outside the application. The release
candidate does not change live hosting. See the [source registry](FINANCIAL-AID-SOURCES.md)
and [Drive runbook](GOOGLE-DRIVE-CABINET.md).

## Verification and screenshots

The screenshot set below was generated on December 12, 2026 (UTC). The
checks in this section describe the design-conformance pass. Google OAuth
and Drive were mocked during browser verification.

- `.\.venv\Scripts\python.exe -m pytest -q --basetemp build/pytest-final-design-regression` passed all 127 tests.
- `node tools/check_flask_browser.mjs` passed the full mocked suite. Tested layouts include 320, 375, 768, and 1280px in both themes. The new browser scenarios use real pointer, keyboard and emulated touch events. They check both arcs, the independent funding explanations, arrival and document disclosures, category search and Quick View, the cross-page tour, and the paired fictional bundle.
- `node tools/flask_design_tokens.mjs --check` passed all 52 text and control contrast pairs. JavaScript syntax checks and `git diff --check` passed.

The local screenshot directory is `build/qa/flask-1797071118875`. I compared the rendered screens with the approved layouts and user feedback, including the redlined home and cost treatment, duplicate guide navigation, long resource stack, and broken tour. The full screenshot set includes both themes and more states than the samples below.

| Screen | Light sample | Dark sample |
|---|---|---|
| Home | [home-light-1280.png](../build/qa/flask-1797071118875/home-light-1280.png) | [home-dark-375.png](../build/qa/flask-1797071118875/home-dark-375.png) |
| Admissions | [guide-light-1280.png](../build/qa/flask-1797071118875/guide-light-1280.png) | [admissions-understand-dark-375.png](../build/qa/flask-1797071118875/admissions-understand-dark-375.png) |
| Financial Aid | [financial-aid-light-1280.png](../build/qa/flask-1797071118875/financial-aid-light-1280.png) | [financial-aid-dark-375.png](../build/qa/flask-1797071118875/financial-aid-dark-375.png) |
| Cost donut | [aid-cost-student-light-1280.png](../build/qa/flask-1797071118875/aid-cost-student-light-1280.png) | [aid-cost-bill-dark-375.png](../build/qa/flask-1797071118875/aid-cost-bill-dark-375.png) |
| Funding | [aid-funding-family-light-1280.png](../build/qa/flask-1797071118875/aid-funding-family-light-1280.png) | [aid-funding-wages-dark-375.png](../build/qa/flask-1797071118875/aid-funding-wages-dark-375.png) |
| Arrival | [aid-arrival-open-light-1280.png](../build/qa/flask-1797071118875/aid-arrival-open-light-1280.png) | [aid-arrival-open-dark-320.png](../build/qa/flask-1797071118875/aid-arrival-open-dark-320.png) |
| Document practice | [aid-document-annotation-light-1280.png](../build/qa/flask-1797071118875/aid-document-annotation-light-1280.png) | [aid-document-annotation-dark-375.png](../build/qa/flask-1797071118875/aid-document-annotation-dark-375.png) |
| Resource Center | [resource-center-scholarships-light-1280.png](../build/qa/flask-1797071118875/resource-center-scholarships-light-1280.png) | [quick-view-kazakhstan-dark-375.png](../build/qa/flask-1797071118875/quick-view-kazakhstan-dark-375.png) |
| Deadlines and Help | [help-light-1280.png](../build/qa/flask-1797071118875/help-light-1280.png) | [deadlines-dark-375.png](../build/qa/flask-1797071118875/deadlines-dark-375.png) |
| Tour | [tour-home-light-1280.png](../build/qa/flask-1797071118875/tour-home-light-1280.png) | [tour-admissions-dark-375.png](../build/qa/flask-1797071118875/tour-admissions-dark-375.png) |
| Sign-in and cabinet | [cabinet-bundle-light-375.png](../build/qa/flask-1797071118875/cabinet-bundle-light-375.png) | [auth-login-dark-375.png](../build/qa/flask-1797071118875/auth-login-dark-375.png) |

## Exact files changed in this pass

```text
PARITY.md
README.md
SCRATCHPAD.md
docs/FINAL-DESIGN-CONFORMANCE.md
docs/FINANCIAL-AID-SOURCES.md
docs/SESSION-LOG.md
docs/WEB-DESIGN.md
parenthub/aid_guidance.json
parenthub/commands.py
parenthub/content.json
parenthub/financial_resources.py
parenthub/main.py
parenthub/static/aid-exploration.js
parenthub/static/app.css
parenthub/static/context-help.js
parenthub/templates/aid.html
parenthub/templates/aid_exploration.html
parenthub/templates/aid_learning.html
parenthub/templates/aid_translation.html
parenthub/templates/base.html
parenthub/templates/context_help.html
parenthub/templates/financial_resource_center.html
parenthub/templates/guide.html
parenthub/templates/home.html
parenthub/templates/icons.html
parenthub/templates/learning_topics.html
tests/test_content_database.py
tests/test_deployment_startup.py
tests/test_financial_resources.py
tests/test_international_aid.py
tests/test_workspace.py
tools/check_flask_browser.mjs
```
