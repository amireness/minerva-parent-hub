# Parent Hub Flask web design

Scope: the owner-requested local Flask application (2026-11-11).
The static Pages prototype remains unchanged. This applies the requested
features and existing repository rules; it adds no native platform scope.

## Structure

Use server-rendered Jinja pages and labeled forms. Public Home, Admissions,
Financial Aid, Help, Deadlines, and the Resource Center remain public.
Google identity opens My Financial Aid Records. A separate Drive consent
screen explains temporary access and user ownership. Retire the prototype
invitation, mock applicant, and planning destinations.

Group the cabinet by academic year. Use cards and native dialogs with a
full-page fallback for document Quick View. Keep the original and translation
on one card. Use the existing palette, typography, compact navigation,
visible focus, and automatic light and dark themes. Stack cabinet cards and
comparisons on narrow screens.

Admissions and Financial Aid share the desktop Topics sidebar and native
mobile selector. Admissions gives each question a public URL, with Back
and Next between topics. It distinguishes applicant, school, and parent
roles, and links to public Minerva sources on each topic.

## Appearance and public references

Flask uses the January 2025 Minerva brand palette with Helvetica Neue,
Helvetica, and Arial fallbacks. Keep Goldenrod and Tangerine accents,
44px controls, visible focus, and automatic light and dark themes. Flask
palette overrides are generated from design-tokens.json. Countdown and
calendar downloads require a verified year, time, and timezone. Keep
published month and day information available independently of those
verified events.

Financial Aid opens directly on Understand. Its five learning topics
use Next and Back, with short labels and a Goldenrod selected-row indicator
in the desktop sidebar and native mobile disclosure. Keep one heading
per topic. Put official requirements beside the Forms topic and give
families direct access to Useful Tools in the same topic workspace. Legacy preparation links lead
to the closest surviving topic or tool.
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

Keep public guidance available without Google. Provide configuration, consent,
empty, validation, exhausted authorization, and conflict states. Protect
mutations with CSRF and serve private pages with no-store. Preserve the
independent-prototype disclaimer. See [Drive cabinet](GOOGLE-DRIVE-CABINET.md)
for storage, privacy, and security requirements.
