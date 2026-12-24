# Financial Aid Resource Center

Useful Tools at `/financial-aid?view=tools` offers public search and browsing
across four categories: financial document references, financial terminology,
external tools, and scholarships and other funding. Local query words
match partial terms, supported original-language names, and curated synonyms.
The country filter narrows document entries. General terms and external links
remain available. Existing glossary, translation, and practice calculator
URLs remain usable.
Resource cards open a Quick View dialog with context, sources, and external links.
Card URLs provide a server-rendered version of the same details when the
dialog is unavailable. The
translation example pairs Russian and English fields from a fictional
Kazakhstan payslip. The sample figures and deductions teach document
structure and do not represent an official form or payroll calculation.

Parents can compare what a document records with what Minerva publicly asks
for and decide what to ask its Financial Aid team. A translated label alone
can hide who issued a payment or why. The reference keeps those distinctions
visible and leaves reporting decisions with families and Minerva.

## Terminology and scholarships

Terminology searches the local glossary first, including partial terms and
aliases. Expand a term for examples and, where supported, Minerva-specific
context and sources. If an eligible single English word has no local match,
visitors can explicitly request a general English definition from
Dictionary API. The app labels these definitions separately and displays
their attribution. Cambridge and Oxford lookup links are available as fallbacks.

Scholarship resources include three featured tools and a collapsible directory
of 32 links from the unofficial ATLAS scholarship-search list, dated
December 10, 2026. Check eligibility and current information with each
provider. Ask Minerva Financial Aid how an award might affect an aid offer.
See the [source registry](FINANCIAL-AID-SOURCES.md) for verification details.

## Maintain the catalog

`parenthub/financial_resources.json` contains the document, terminology, and
external-tool collections, the country list, and a shared source registry.
`parenthub/scholarship_sources.json` contains the grouped ATLAS links.
Catalog entries have stable stored IDs and source
keys, plus a short card summary. Document records also carry a country, original and English titles,
language, category, purpose, issuer, usual fields, terminology note,
ambiguity, verification date and status, and a question for Minerva.

For a new country or term, inspect the actual authority's publication, form,
or provider documentation. Add a stable ID and source keys, record the
verification date and exact scope, and supply only supported aliases.
Keep different forms, tax years, benefit programs, and translations distinct.
Run the resource-center tests after a change. The renderer omits entries
with missing or unsafe source links. Source outages are research gaps.
Review the source and the text together before expanding coverage.

## Scope and open questions

The initial sample covers one document per country. It leaves additional
document types, issuers and tax years for further research. Published Minerva
guidance mentions income statements and local equivalents, with acceptance
of the individual examples still to be confirmed. External translation
services provide language help and have their own privacy terms. The practice
converter uses dated fictional rates and links to an external reference for
real rates. The practice rates are for general reference. Follow Minerva's
application currency guidance for submitted information.

The center collects no documents, account numbers, or financial details and
creates no database records. Ordinary searches use local reference data on
the Flask server. Search terms appear in the page URL and may appear in
server access logs. An explicit online dictionary lookup sends the normalized
word in the request URL to `api.dictionaryapi.dev`. The request carries no
application account information, authentication headers, cookies, or cabinet
data. Choosing a Cambridge or Oxford lookup link opens that provider with
the word in the destination URL.
Use general vocabulary in search fields.

Questions for the Financial Aid Coordinator:

- Which issuing authorities and alternative documents can first-year
  applicants use for each country, and which reporting periods apply?
- When is a full or certified translation required, and what formats and
  translators qualify?
- How should applicants describe an ambiguous allowance or supplement in
  Minerva's own forms?
- If a Minerva form requests converted amounts, which currency, date, and
  exchange-rate source should applicants use?
