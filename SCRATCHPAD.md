# Project Scratchpad: Minerva Family Hub

> Active working notes, loaded into every session, so keep it small.
> Keep only the two most recent session-log entries; roll older ones
> word for word into `docs/SESSION-LOG.md` (create it on the first roll).
>
> See `PARITY.md` for the cross-platform feature matrix (the single
> source of truth; don't duplicate rows here).
>
> New to this template? Start with `docs/path/00-why-we-build.md` and
> `docs/path/01-first-prototype.md` before filling anything in.
>
> The Current State block below is injected at every session start.
> If it drifts behind the code, fix it FIRST, then work. A stale
> scratchpad is worse than none.

## Current state

- **2026-12-25** The local Flask explorer separates provider awards from the 32 ATLAS websites. Native clients remain deferred. Public provider details need periodic review.

- **Design conformance (2026-12-12)**: The approved handoff supersedes
  the duplicate guide navigation and footer tour. The local candidate
  uses focused question routes and a tour driven by the highlighted
  controls. See docs/FINAL-DESIGN-CONFORMANCE.md for release gates.

- **Published state**: Static Pages release 1.0.1 and the Render demo
  remain as published.
- **Local cabinet**: Google OpenID Connect replaces invitations and
  passwords. Drive consent opens a personal cabinet with year-based
  bundles, reporting history, outcomes, and comparison. Public guides,
  the Resource Center, and deadlines retain public access. Legacy SQLite
  tables remain intact.
- **Owner feedback (2026-11-11)**: The first UI was too plain, text-heavy,
  narrow, and difficult to navigate. **Why:** The parent workspace should
  be intuitive and professional, with official facts kept separate from
  private planning. See docs/WEB-DESIGN.md and Decision 057.
- **Owner clarification (2026-11-04)**: Do not suggest Minerva lacks parent
  resources. **Why:** Its Parents & Families page already covers general
  information and links to admissions. The open question concerns the
  parent's own admissions steps.
- **Open content limits**: Official deadlines omit years. Parent access,
  consent duties, and separate financial submission remain unconfirmed.
- **Winter UX feedback (2026-12-12)**: The owner asked for a charcoal-first,
  question-led tool and removed the inline question-mark block. **Why:**
  People should find their own answers, distinguish billed costs from
  personal spending, and explore the tour on demand.
- **Winter iteration (2026-12-12)**: Family Hub changes are local. See
  the Financial Aid source registry and Drive cabinet diagnostics. The
  records workspace uses the existing Google Drive folder and manifest.
- **Next**: Owner review with fictional files and designated OAuth test
  accounts. Live provider testing, privacy and security review, and real
  parent feedback remain open. See docs/GOOGLE-DRIVE-CABINET.md.

---

## Milestones

### M0: Project setup

- [ ] Platform set decided + logged in DECISIONS.md
- [ ] AGENTS.md filled in with project identity (app name, what it
      does, tech-stack specifics, design tokens)
- [ ] PARITY.md skeleton sections filled in with intended verbs
- [ ] **Web**: runs locally out of the box
      (`python3 -m http.server 8080`, then http://localhost:8080);
      `index.html`, `css/styles.css`, `js/app.js` render your first
      view; GitHub Pages enabled
- [ ] **Apple (universal)**: the project is generated from
      `project.yml` by the agent, never clicked through Xcode. Rename
      `AppName` and the bundle ids in `project.yml` (no spaces), run
      `xcodegen generate`, then build unsigned for iOS Simulator,
      tvOS Simulator, and macOS and run the Core tests, per
      `apple/README.md`. ONE target, four destinations; sources stay
      in `apple/`; `AppVersion.xcconfig` is already wired
- [ ] **Android**: `cd android && ./gradlew :app:assembleDebug`
      builds out of the box; open `android/` in Android Studio; rename
      the package from `com.example.appname` to your reverse-DNS and
      rebuild; smoke-test on a device or emulator
- [ ] **CI / submission**: `.github/workflows/appstore-build.yml`
      (one workflow covers iOS + macOS + tvOS) with the seven signing
      secrets seeded per `docs/CLOUD-SUBMISSION.md`;
      `.github/workflows/android-build.yml` for CI builds and
      `.github/workflows/play-release.yml` to publish to Play (internal
      track first, then promote)
- [ ] First commit pushed

### M1: [First user-visible capability]

<!-- One sentence: what can a user DO after this milestone? -->

Before implementing, run the `learning-orientation-design` skill:

- [ ] Deepens understanding
- [ ] Invites participation
- [ ] Supports agency
- [ ] Clarity over cleverness

**Acceptance criteria** (observable by users, not developers):

- [ ] Web: …
- [ ] iOS: …
- [ ] macOS: …
- [ ] tvOS: …
- [ ] Android: …

**Parity check**: update PARITY.md row(s) for this capability in
the same change set. Reject the PR if PARITY.md is silent.

### M2: [Second user-visible capability]

- Learning-orientation check passed
- **Acceptance**:
  - [ ] Web: …
  - [ ] iOS: …
  - [ ] macOS: …
  - [ ] tvOS: …
  - [ ] Android: …

---

## When to add a binding design doc

When a platform crosses ~5 views OR you find yourself making
inconsistent UI choices, create that platform's binding doc
(`tvOS-DESIGN.md`, `iOS-DESIGN.md`, `macOS-DESIGN.md`, `WEB-DESIGN.md`,
`ANDROID-DESIGN.md`), seeded from the matching per-platform template
in `docs/templates/` (start from `PLATFORM-DESIGN-template.md`, the
index). Invoke
`binding-design-doc-discipline` for the workflow. Treat as binding
from the moment it exists.

The sibling docs share a shape: the **principles** are identical;
the **idioms** they reference diverge per platform. Deliberate
rule inversions between platforms (tvOS auto-focuses Play; iOS
never steals focus) are stated explicitly so they don't get
"harmonized" away.

---

## Open questions

- Which two people will the owner talk to, and what do their stories show?
- Does the owner's noticing log support the leading candidate?
- Do existing official resources already solve the information problem?
- Which parent participation routes exist beyond the public page, and
  what does providing under-18 parent contact details trigger?
- Which cycle years, cutoff times, and binding aid rules apply?
- What parent actions and communications are required for minors?
- Would a real parent find the proposed activity useful?
- Who will review source wording and keep it current? See the source note
  for unsent Admissions and Financial Aid questions.
---

## Out of scope (intentionally)

Document explicitly-rejected ideas so future sessions don't
re-litigate them. "We thought about this and chose not to design it
now" is far more useful than silently re-arriving at the same answer.

When a request gets declined, write a row. Format:
`**Idea**: Why declined. Revisit when …` (revisit condition lets
the entry retire when circumstances change).

| Idea | Why declined | Revisit when |
|---|---|---|
| Separate parent financial aid submission | Owner excluded it from Week 1; confidentiality unconfirmed | Owner authorizes later exploration and Minerva confirms the workflow |
| Google Sign-In, student-managed invitations, and revocation controls | First iteration uses existing authentication and local development issuance | Owner scopes a later iteration |
| Official application integration | Owner limited this iteration to synthetic data | Owner explicitly authorizes a separate scope |
| Embedded document viewer, event calendar, forced onboarding | The winter scope keeps authorized Drive links, the official events link, and optional help | Owner requests a separate scope |

---

## Session log

<!-- Append-only. Format: state found → work done → state left.
     Keep entries short: one paragraph per session. -->

**2026-12-12: Winter UX redesign.** Found: the owner wanted clearer guide
entry points and a tour tied to actual controls. Done: added question
indexes, a spotlight tour, and separate views of charges and personal
costs. Left: real-family observation and live hosted checks remain open.

**2026-12-12: Design conformance.** Found: the handoff rejected the
duplicate guide navigation, static aid figures, stacked resource lists,
and tour that lost its step on navigation. Done: implemented focused
routes and interactive public tools without changing private storage.
Left: review the local candidate and complete the hosted and privacy gates.
