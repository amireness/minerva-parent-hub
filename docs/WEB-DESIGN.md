# Parent Hub Flask web design

Scope: the owner-requested local Flask application (2026-11-11).
The static Pages prototype remains unchanged. This applies the requested
features and existing repository rules; it adds no native platform scope.

## Structure

Use server-rendered Jinja pages and ordinary links and labeled HTML forms.
Home becomes the parent overview after login. A valid accepted invitation
shows a read-only synthetic timeline, the current stage, the next milestone,
and a parent preparation action. Give each linked applicant a separate
timeline. Keep planning completion on the planning screens.
Otherwise Home shows the invitation form. Personal planning has its own
signed-in page and remains available independently of invitations.
Use one shared navigation bar with role-appropriate destinations.
Public Home leads to Admissions, and parent Home leads with a next action
and the demo application summary. Show verified upcoming deadlines on
Home and keep incomplete cutoff information with published round dates.
Show Help in the shared header and keep official contacts apart
from saved questions. Use native disclosures for application stages and
guidance. Guide the parent from the current stage to one financial aid action. Group
checklist, reminders, and questions under the secondary Planning workspace.
Place additional
invitation acceptance in Account, with the existing acceptance endpoint.
Public guidance, aid,
resources, and deadlines remain readable without an account. Private
checklists, reminders, and questions require login. Create and edit forms
have their own URLs. Search and topic filters use GET query parameters.

Admissions and Financial Aid share the desktop Topics sidebar and native
mobile selector. Admissions gives each question a public URL, with Back
and Next between topics. It distinguishes applicant, school, and parent
roles, and links to public Minerva sources on each topic.

## Appearance and content

Flask uses the January 2025 Minerva University Brand Standards palette.
White, Obsidian, Charcoal, and warm grays define the surfaces. Goldenrod
and Tangerine accent interactive elements and use Obsidian for button text.
Generate the Flask overrides in design-tokens.json with
tools/flask_design_tokens.mjs. The header uses the plain Parent Hub name.
Use one centered content column for Home and Application progress.
Financial Aid uses the wider workspace, with document rows that stack on
small screens. Preserve the existing responsive planning layouts. Use
44px controls, compact navigation,
active-page markers, and a consistent footer. Cards organize sections;
individual list rows use spacing/dividers, not repeated tinted boxes.
Home explains the product to visitors. Use Helvetica Neue, Helvetica, and
Arial for headings and body text. Preserve automatic light/dark themes.
Keep the original source-derived guidance and confirmation questions.
Checklist entries distinguish personal preparation from applicant duties.
Completion is personal planning, never an application status. Official
deadline month/day text is not converted into an inferred calendar year.
Countdown and calendar downloads require a verified year, time, and
timezone. When an applicant's round is recorded, favor that round and
generally applicable events.
Personal reminders have parent-selected dates and no email delivery.

Show a file list and count linked example categories. Use native disclosures
for details and an inline chooser for adding and replacing a fictional
Google Drive link. Keep application stages separate from document counts.
Sharing a document's presence is an explicit Parent Hub action. Replacing
or removing a file clears the share. Category examples come from
returning-student guidance. First-year details await the specialist interview.

Financial Aid opens directly on Understand. Its five learning topics
use Next and Back, with short labels and a Goldenrod selected-row indicator
in the desktop sidebar and native mobile disclosure. Keep one heading
per topic. Put official requirements beside the Forms topic and give
families direct access to Useful Tools in the same topic workspace. Legacy preparation links lead
to the closest surviving topic or tool. Private checklist records remain
stored, and Planning keeps its separate checklist.
Useful Tools opens the public [Financial Aid Resource Center](FINANCIAL-RESOURCE-CENTER.md).
Use one labeled GET search for the three reference collections, with an
optional country filter for document records. Show the original-language
title and dated official evidence alongside each country entry. Keep
Minerva's published requirements and questions for its Financial Aid team
visibly separate. Existing resource URLs stay available. Currency practice
is secondary and its fictional inputs stay in the browser.
Use compact resource cards with a short purpose and one native modal Quick
View for explanations, sources, and external links. Keep the result grid
stationary and restore focus to the card on dismissal. Without JavaScript,
serve the same details at the card's URL. Line up the Russian and
English fields in the fictional Kazakhstan payslip example.

## States and privacy

Browser navigation supplies loading feedback. Empty lists have a creation
link; failed validation retains entered values and displays errors.
HTTP 400/404/413/500/503 pages show a recovery link; failed writes roll back.
An offline notice disables mutations when JavaScript detects disconnection;
without JavaScript the browser reports connection failure. No offline queue,
service worker, or caching of private pages. Login gates explain sign-in.
Use CSRF-protected POST for every mutation, including logout and deletion.
Show only the signed-in user's records. No financial uploads or applicant
credentials. Maintain the independent-prototype notice on every page.

## Requested workspace and guidance

The requested progress indicator shows personal task completion, never
admissions likelihood, a score, or official status. Welcome uses the account
email. Reminder/question previews and next actions use owner-scoped queries.
Suggestions first ask for an unsaved age group, otherwise link to the first
incomplete parent preparation item. Never ask parents to do applicant work.
Guidance has five anchored sections: application, parent involvement, aid,
deadlines/planning, and official support. Consolidate uncertainty in relevant
sections and the shared footer. Preserve source-derived facts; concise
resource summaries and homepage copy are explicitly requested by the owner.
No runtime external requests, embedded official pages, or new dependencies.
