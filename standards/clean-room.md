# Clean room

This repository rebuilds features that Odoo sells only in Enterprise. It does that
**only from public descriptions of behaviour**, never from Enterprise code and never by
examining a running Enterprise system. This standard is how we make that true, and how
we can prove it later.

Background: in 2017 Odoo sued Flectra, a fork that had copied Enterprise code. Building
the _features_ is legitimate. Copying the _code_, assets or wording is not. Enterprise
customers are also bound by a confidentiality clause covering Odoo's "know-how", so no
one may use their company's Enterprise instance as a reference.

## 1. Allowed sources for specs

A spec MAY learn from these:

1. **Odoo's public documentation** (odoo.com/documentation) and its public release
   notes, for _what a feature does_. The docs are CC-BY-SA: take ideas and behaviour,
   never sentences.
2. **Public videos and tutorials**, including Odoo's own YouTube channel and Odoo
   Experience talks, as a description of behaviour only.
3. **Odoo Community source** (`odoo/odoo`, LGPL-3) and **OCA source** (github.com/OCA).
4. **Standards and law**:
   - DGII's published XSDs, technical documents, formats and test cases;
   - Ley 32-23 and Decreto 587-24;
   - public API documentation from Meta, Twilio and others;
   - RFCs.
5. **Open-source libraries under a licence on `licences.md`**, for example `dgii-ecf`
   (MIT).
6. **General knowledge**: textbooks, papers, and how comparable open products (Mautic,
   n8n, Cal.com and others) behave.

## 2. Forbidden, always

- Odoo Enterprise source in any form: the `odoo/enterprise` repo, mirrors, leaks, forks,
  pip or deb packages, minified JS or CSS pulled from a running instance, decompiled
  anything, or snippets in forum posts. **Searching for it counts.**
- Proprietary third-party Odoo modules' source.
- Operating, logging in to, querying or screenshotting any Odoo Enterprise or Odoo
  Online database, trial or demo.
- Copying assets or wording: icons, illustrations, CSS, UI strings, help text, email
  templates, demo data, report layouts, sentences from the docs.
- Writing from remembered knowledge of Enterprise internals (model names, field names,
  XML ids, code structure). If a fact doesn't come from an allowed source, it does not
  go in.

If you meet forbidden material by accident: stop, do not use it, delete any local copy,
and record it in the spec's or PR's provenance notes ("encountered X at URL, not used").

## 3. Roles

|        | Spec session                                         | Implementation session                        |
| ------ | ---------------------------------------------------- | --------------------------------------------- |
| Reads  | allowed sources (§1)                                 | the spec, Community and OCA source, standards |
| Web    | yes, allowed sources only                            | **none** (enforced by the launcher)           |
| Writes | `specs/<module>.md` and `specs/_sources/<module>.md` | the module, its tests, `CLEANROOM.md`         |
| Never  | writes module code                                   | reads the web or the spec's raw sources       |

One session never takes both roles for the same module. The launcher records which
session did what.

## 4. Spec format

`specs/<module>.md`, using `specs/_template.md`:

- what the feature is for and who uses it;
- behaviour: screens, actions and results, written as numbered requirements (R1, R2…)
  that tests can cite;
- data the feature keeps, in our own terms (not Enterprise's model or field names);
- acceptance tests: concrete examples with inputs and expected results;
- what is out of scope;
- open questions.

`specs/_sources/<module>.md` lists every source used. Each entry gives the URL, the date
it was read, a sha256 of the fetched content where possible, and one line on what was
taken from it.

## 5. CLEANROOM.md in each module

```markdown
# Clean-room record: <module>

- Spec: specs/<module>.md @ <commit>
- Spec sources: specs/\_sources/<module>.md @ <commit>
- Spec session: <session id>, <date>
- Implementation session(s): <session id>, <date>
- Reused code: <Odoo Community files, with licence> or "none"
- Encountered forbidden material: <details> or "none"
```

## 6. Checks before publishing

Before the repository or a module goes public:

- every module has a complete `CLEANROOM.md`;
- a snippet scan (SCANOSS) finds no match to proprietary code;
- every asset has a row in `ATTRIBUTION.md`.

A check that cannot show a module is clean answers UNKNOWN, never CLEAR.
