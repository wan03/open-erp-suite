---
module: l10n_do_ecf
status: ready
spec_session: 4e798943-986a-498b-a619-e48225e5c6fe
date: 2026-11-30
revised_by: c3a42eb5-15f3-4aa8-ab60-e1fc6b606228
revised: 2026-11-30
---

# Revocation checks for trusted signers of buyer responses (CRL)

## Purpose

`l10n_do_ecf` R70a lets a signed ACECF (commercial approval) or ARECF (receipt) from a
buyer change an e-CF's state when its certificate is trusted for the buyer. One way to
be trusted is R70a.1 (b): the certificate names the buyer's RNC (R70a.9), and the
certificates the response carries in its `KeyInfo` chain it to a trusted root that
applies to the e-CF's company (R70a.2, R70a.3). A certificate can chain correctly and
still have been revoked by its authority, for example after its key leaked. This spec
adds the missing check. A scheduled job downloads and caches the certificate revocation
lists (CRLs) that the Dominican accredited authorities publish. A response is trusted
through a CA chain only if every certificate in the chain below the root is checked
against a current CRL and none is listed. When a certificate is revoked, or its CRL is
stale or missing, the response goes to `pending_review` as R70a describes.

Users: system administrators add trusted roots and revocation sources and fix failing
downloads. Accounting managers watch the revocation lists of their companies. Invoicing
users see why a response is waiting for review.

### Relation to `specs/l10n_do_ecf.md`

This spec extends `l10n_do_ecf` (R65, R68–R70b, R100, R102). It does not create a new
module. To keep the numbers apart from that spec's, requirements here are **RV1…RV27**,
acceptance tests **TV1…TV22**, and open questions **QV1…QV9**. "(our design)" marks
behaviour that no allowed source prescribes and that we chose. The daily download, the
CRL cache and the `pending_review` outcome follow the maintainer's direction of
2026-11-28 (issue #33).

**Revision of 2026-11-30 (issue #40).** The first version of this spec (#39) was written
before R70a.1–R70a.9 were merged (#35, and 772c7c2 for R70a.9). This revision aligns it
with them:

- only system administrators manage roots and revocation sources; accounting managers
  read them (R70a.2; RV19, RV20);
- intermediate certificates are never stored as certificates. Paths come only from the
  response's `KeyInfo` (R70a.3), and automatic sources come from the distribution points
  of the roots and of the certificates that responses carry (RV2, RV5);
- sources, cached CRLs, their visibility and alerts follow the company of the root they
  belong to. A root without a company serves every company (RV7, RV20, RV21, RV24);
- the check uses R70a.4's signing time and receipt time (RV4, RV17).

It also writes in the maintainer's decisions of 2026-11-30: QV1 is settled by R70a.9;
QV2, QV3 and QV4 are decided as option A (RV8, RV17, RV3). QV5 keeps its default but is
still open.

The measurement the issue asked for is in Appendix B. In short:

- INDOTEL lists eight accredited certification authorities. Seven publish their CA
  certificates, and every one of those seven publishes **CRLs over plain HTTP**, usually
  at two mirror URLs. Six of them also run OCSP. Digito's issuing CA has no OCSP. The
  eighth authority, Thomas Signe Copel, publishes no Dominican root, so it could not be
  measured.
- Every CRL URL measured on 2026-11-30 answered HTTP 200 in under 0.7 s. The only
  exception was Cámara de Comercio's legacy port-8080 endpoints, which timed out. One
  authority (Avansi) now answers with a 301 redirect to another host.
- Sizes: the CRLs of the issuing CAs, which cover end-entity certificates, are 0.5 KB to
  90 KB, with 0 to 1,843 entries. The root CRLs, which cover intermediate CAs, are under
  1 KB.
- Validity windows (`nextUpdate − thisUpdate`) of the issuing-CA CRLs are **1 day**
  (Novosit, ABA, Lleidanet/inDenova), 3 days (Digito), 4 days (Viafirma, OGTIC) and 7
  days (Cámara de Comercio, legacy Avansi). Root CRLs are valid 180 to 365 days. Every
  issuing-CA CRL had been issued less than 8 hours before it was fetched.
- Every published hierarchy has two levels: root → issuing CA → end-entity certificate
  (Appendix B.1).

The 1-day windows matter. A job that downloads once a day at a fixed hour would hold an
expired CRL for most of the day, and every response would go to review. RV8 therefore
downloads each list at least daily, and also again whenever it is about to expire. The
maintainer chose this on 2026-11-30 (QV2).

### Terms

| Term               | Meaning                                                                                                                                                                                |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CRL                | Certificate revocation list (RFC 5280 §5): a list, signed by a CA, of the serial numbers of the certificates it has revoked, with `thisUpdate` and `nextUpdate` times.                 |
| Distribution point | The URLs in a certificate's CRL Distribution Points extension (RFC 5280 §4.2.1.13), where the CRL that covers that certificate is published.                                           |
| Trusted root       | A record on R70a.2's list of trusted roots: a self-issued CA certificate added by a system administrator, with an optional company.                                                    |
| Applicable roots   | For an e-CF of company _X_: the trusted roots of _X_ plus the trusted roots without a company (R70a.2).                                                                                |
| Path               | The chain R70a.3 builds for a signer: the leaf → zero or more intermediate CA certificates taken from the response's `KeyInfo` → an applicable root.                                   |
| Anchor             | The trusted root record (or records, R70a.6) at the top of a path.                                                                                                                     |
| CRL signer         | The CA whose CRL covers a certificate: the next certificate up in its path. It is identified by its subject name and the SHA-256 of its public key (SubjectPublicKeyInfo, DER).        |
| Revocation source  | Our record for one CRL: the trusted root it belongs to, the CRL signer's subject and public key, the ordered URLs where the CRL is published, and the last CRL downloaded (RV5, RV11). |
| Receipt time       | As R70a.4: the server clock when the module received the response.                                                                                                                     |
| Signing time       | As R70a.4: the time the response states (`FechaHoraAprobacionComercial` or `FechaHoraAcuseRecibo`), read in GMT-4.                                                                     |
| Current            | A cached CRL is current at time _t_ when `thisUpdate` ≤ _t_ + 5 minutes and _t_ < `nextUpdate`.                                                                                        |
| Stale              | A cached CRL whose `nextUpdate` is at or before the time of the check.                                                                                                                 |
| Revocation-clear   | Every checked certificate of a path has a current CRL from its CRL signer, and no such CRL lists it (RV14).                                                                            |

## Behaviour

### A. Which responses and certificates are checked

- **RV1. Where the check applies.** The check runs on every ACECF received at the
  approval service (R68–R70) and every ARECF returned by a buyer (R65) that has passed
  R69's checks and whose signer R70a would trust through the **CA-chain branch** (R70a.1
  (b)): the leaf names `RNCComprador` (R70a.9), its path to an applicable root verifies
  (R70a.3), and the time and key-usage rules hold (R70a.4, R70a.5). Such a signer is
  trusted only if its path is also revocation-clear. Otherwise the response is handled
  exactly like an untrusted one under R70a, with the reasons of RV14 recorded. An ACECF
  is kept in `pending_review` with an activity on the move, and the module still answers
  HTTP 200. An ARECF gives the delivery state `received_unverified`. A response that
  R70a already refuses to trust for another reason gets no revocation check.
- **RV2. Which certificates are checked.** The check covers each certificate of the path
  except the root: the leaf and every intermediate CA certificate, as carried in the
  response's `KeyInfo`. The root is the trust anchor. An administrator distrusts it by
  removing it from the list, not through a CRL (RFC 5280 §6.1). Nothing in this spec
  completes or builds a path. A response whose `KeyInfo` lacks an intermediate has no
  path under R70a.3, and no source or cached CRL changes that.
- **RV3. The fingerprint branch (maintainer decision, 2026-11-30, QV4 = A).** When R70a
  trusts the leaf through a pin (R70a.1 (a)), and the certificates in `KeyInfo` also
  give it a path to an applicable root (R70a.3), the module checks the leaf and the
  intermediates as RV13 does, including creating sources and requesting refreshes. Only
  a positive `revoked` result holds the response: it goes to `pending_review` with that
  reason. `stale`, `missing` and `no_source` do **not** hold a pinned certificate,
  because a user explicitly trusted it. A pinned certificate without such a path, for
  example a self-signed one or a leaf sent without its intermediate, gets no revocation
  check. When a signer qualifies under both branches, this rule (RV3) is the one
  applied. The CA-chain branch (RV1) keeps "stale or missing → review".
- **RV4. Times (R70a.4).** The check is made at the response's receipt time, by the
  server's UTC clock: a cached CRL counts only if it is current at the receipt time. The
  signing time plays no part in the revocation decision. It cannot make a revocation
  harmless: a certificate whose serial number is on a current CRL counts as revoked
  whatever its revocation date, including a revocation date after the signing time,
  because the signer writes the signing time and could backdate it. Any reason code
  counts, including `certificateHold` (code 6). R70a.4 already requires each certificate
  of the path to be valid at both the signing time and the receipt time, so certificates
  that have expired, which a CA may drop from its CRLs, never reach this check.
  Re-checks use the time of the re-check, with the limit of RV17.
- **RV5. Revocation sources.** A revocation source belongs to one trusted root record
  and has that root's company (none for a root without a company; RV24). It holds:
  - the CRL signer's subject, public key (SubjectPublicKeyInfo, DER) and the SHA-256 of
    that key, and whether the signer's certificate allowed CRL signing (a keyUsage
    extension without `cRLSign` does not);
  - an ordered list of one or more URLs, and the URLs ignored under RV6;
  - an origin (`root`, `response` or `manual`), an active flag, and the cached CRL
    (RV11).

  The CRL signer's key is kept only to verify this source's CRLs (RV10). It is not a
  stored intermediate in R70a.3's sense: it is never on the root list, never an anchor,
  and never used to build or complete a path (QV8). Sources are created in three ways:
  1. **From a root (origin `root`).** When a system administrator adds a root, each
     usable distribution point of the root's own certificate gives a source. Its CRL
     signer is the root. (Digito Root CA is the only measured root that carries one,
     Appendix B.2.)
  2. **From a response (origin `response`).** The first time a response shows a
     distribution point that no source of its anchor has, RV13 records it. The CRL
     signer is the next certificate up in that response's path: the intermediate from
     `KeyInfo` for a leaf, the root for an intermediate. The source also records when it
     was first seen and which response showed it.
  3. **Manually (origin `manual`)** by a system administrator (RV19), who uploads the
     CRL signer's certificate and types the URLs. Manual sources serve two purposes.
     They cover CAs whose certificates carry no usable distribution point. They also let
     an administrator pre-load the list of an issuing CA before any response under it
     has arrived (Appendix B.3 gives the measured URLs). Without that, the first
     response under each issuing CA is held as `missing` until the next refresh (RV13),
     and is then applied automatically (RV17).

  One distribution point (all its `fullName` URIs, in the order the certificate lists
  them) gives one source. Certificates with the same CRL signer that list the same URIs
  share one source. A distribution point that shares a URL with an existing source of
  the same anchor and CRL signer uses that source (RV7), and no duplicate is created.

- **RV6. Usable URLs.** Only `http://` and `https://` URIs are used. Other schemes, such
  as `ldap://` and `file://`, are ignored and listed on the source as ignored. A
  distribution point that has `cRLIssuer` or `reasons` set is ignored, because indirect
  and partitioned CRLs are not supported (our design; no measured authority uses them).
- **RV7. Which source covers a certificate.** A source covers certificate _C_, in a
  response for an e-CF of company _X_, when all of these hold:
  - it is active;
  - it belongs to an anchor of _C_'s path that is an applicable root of _X_;
  - its CRL signer's subject and key hash equal those of _C_'s issuer in the path;
  - it shares at least one URL with _C_'s usable distribution points, or _C_ has no
    usable distribution point and the source is manual.

### B. Downloading and caching

- **RV8. Scheduled refresh (maintainer decision, 2026-11-30, QV2 = A).** A scheduled
  action, "Refresh e-CF revocation lists", runs every hour. On each run it downloads
  each active source that is **due**. A source is due when any of these holds:
  1. it has never been downloaded successfully;
  2. its last successful download is 24 hours old or older;
  3. its cached `nextUpdate` is less than 2 hours away, or has already passed;
  4. a refresh has been requested for it (RV13, RV19).

  Sources that are not due are skipped. Each list is therefore downloaded at least once
  a day, again in the 2 hours before its `nextUpdate`, and on every run after its
  `nextUpdate` until a newer CRL arrives. System administrators can change the action's
  interval as for any scheduled action. A run handles every due source even if some of
  them fail.

- **RV9. Fetching.** For a due source the module sends a plain HTTP GET to each URL in
  order, with no credentials or cookies, until one returns a CRL that passes RV10.
  - Each URL has a 30-second timeout (R102). `https` URLs verify TLS as R102 requires.
  - The module follows up to 3 redirects. They may go to another host, because Avansi's
    URLs redirect to `avansicrl.firmaprofesional.com`, but only to `http` or `https`.
  - The body may be at most 10 MB (our design; the largest list measured is 90 KB).
    Anything larger counts as a failure for that URL.
  - A body in DER, or in PEM (`-----BEGIN X509 CRL-----`), is accepted.

  One URL failing is not an error if a later URL succeeds.

- **RV10. Validating a downloaded CRL.** The module accepts a downloaded CRL only if all
  of these hold, checked in this order. The first one that fails rejects the CRL and
  gives the error kind in brackets:
  1. it parses as an X.509 v2 CRL [`parse`];
  2. its issuer name equals the source's CRL signer subject [`issuer`];
  3. its signature verifies with the source's CRL signer key, using an algorithm that
     R70a accepts for certificate signatures (QV5) [`signature`];
  4. the source's CRL signer is allowed to sign CRLs (RV5) [`signature`];
  5. it has no Delta CRL Indicator. Its only critical extension, if any, is Issuing
     Distribution Point, and that extension does not set `indirectCRL`,
     `onlySomeReasons` or `onlyContainsAttributeCerts` [`unsupported`];
  6. it has a `nextUpdate`, and its `thisUpdate` is no more than 5 minutes in the future
     [`dates`];
  7. it is not older than the cached CRL. If both carry a CRL number, the new number is
     at least the cached one, and the new `thisUpdate` is not earlier than the cached
     one [`rollback`].

  A CRL that passes, but whose `nextUpdate` has already passed, is still stored, and the
  source shows as stale.

- **RV11. Storing.** When a download succeeds, the module replaces the cached CRL of the
  source in one transaction. It stores:
  - the raw bytes, their sha256 and size;
  - the URL that answered and the download time;
  - `thisUpdate`, `nextUpdate`, the CRL number and the entry count;
  - the revoked serial numbers, each with its revocation date and reason code.

  It also clears the requested-refresh flag and resets the consecutive-failure count.
  Only the latest CRL of each source is kept. When a download fails, the cached CRL
  stays as it was, and stays usable while it is current. The module records the attempt
  time, each URL tried with its result (connection error, timeout, HTTP status, too
  large, or the RV10 kind), and the count of consecutive failures.

- **RV12. Source state.** Each source shows one of three states, computed at the time of
  display or check: `current` (it has a cached CRL that is current), `stale` (it has a
  cached CRL whose `nextUpdate` has passed) or `missing` (nothing cached yet). It also
  shows whether its last attempt failed.

### C. Checking a path

- **RV13. Per certificate.** For each certificate _C_ that RV2 checks, the module looks
  at the sources that cover _C_ (RV7) and gives _C_ one result:
  - `no_source`: no active source covers _C_. Either _C_ has no usable distribution
    point and no manual source covers it, or only archived sources match its
    distribution points (RV19).
  - `missing`: _C_ has usable distribution points, and no source of its anchors, active
    or archived, with _C_'s CRL signer, shares a URL with them. The module creates the
    source (RV5.2), requests a refresh and wakes the scheduled action to run as soon as
    possible. When the path's anchor certificate is on two applicable root records (one
    of the e-CF's company, one without a company; R70a.6), the new source goes on the
    company's record (our design). The same result is given when an active covering
    source exists but has no cached CRL.
  - `stale`: every covering source with a cached CRL is stale. The module also requests
    a refresh for those sources.
  - `revoked`: a current covering CRL lists _C_'s serial number. The module records the
    revocation date and reason code.
  - `clear`: at least one covering CRL is current and no current covering CRL lists _C_.

  When results conflict, `revoked` wins over everything else, and `clear` wins over
  `stale` and `missing`.

- **RV14. Outcome.** A path is revocation-clear only if every checked certificate is
  `clear`. Otherwise the response is handled as RV1 (or RV3) says. Its review record
  lists, for each certificate that is not `clear`: the certificate's subject, its serial
  number in hex, its issuer, the result, the source URLs, and one of these details:
  - for `revoked`, the revocation date and reason;
  - for `stale`, the cached `nextUpdate`;
  - for `missing`, the last download error, if there is one.

  The activity of R70a names the reason in plain words. For example: "the signer's
  certificate was revoked on 03-11-2026", "the revocation list of _issuer_ is out of
  date", "no revocation list of _issuer_ could be downloaded", "_issuer_ publishes no
  revocation list".

- **RV15. No downloads during a check (our design).** A check reads only the cache. It
  never downloads anything while a buyer's request is being answered. It can only create
  a source and request a refresh (RV13). This keeps the response time of the approval
  service bounded, and stops an incoming post from making the server fetch URLs at that
  moment.
- **RV16. The buyer is not told.** Revocation outcomes never change the HTTP answer to
  the buyer: R70a's HTTP 200 and R70b's opaque refusals stay as they are. The specific
  reason is only stored and logged.

### D. Re-checking responses held for a stale or missing list

- **RV17. Automatic re-check (maintainer decision, 2026-11-30, QV3 = A).** When a
  response is held, its review record keeps a snapshot of the e-CF's state: the e-CF
  document's DGII state, and the move's commercial-approval state (ACECF) or delivery
  state (ARECF). When a source is refreshed successfully, the module re-evaluates each
  response in `pending_review` that meets all of these:
  - it was held only because of a missing or stale CRL: every reason on its review is
    `stale` or `missing`. A review with any `revoked` or `no_source` reason is not
    eligible (QV9);
  - at least one of those reasons concerns this source;
  - its receipt time is at most 30 days before the re-check (exactly 30 days is still
    eligible).

  The module reads the path again from the response's stored XML. It reruns R70a's trust
  check with the response's original signing time and receipt time, against the roots
  that apply now. It then reruns RV13 and RV14 at the time of the re-check, using only
  CRLs whose `nextUpdate` is after the response's receipt time. Eligible responses are
  handled in order of receipt time, oldest first. Then:
  - If the path is now revocation-clear, and the e-CF's state equals the snapshot, the
    module applies the response as if a user had accepted it under R70a, without pinning
    its certificate. It marks the review "accepted automatically after the revocation
    check" with the time, marks the activity done, and posts a note in the move's
    chatter. The note names the kind of response, the signer's subject, the CRL signers
    whose lists were refreshed, and the time.
  - If the path is now revocation-clear but the e-CF's state differs from the snapshot,
    the review stays pending for a user to decide. Its result lines are updated, and it
    notes that the revocation check now passes.
  - If a certificate is now `revoked`, the review stays pending and its reason becomes
    `revoked`.
  - Anything else leaves the review unchanged. That covers R70a no longer trusting the
    signer (for example, its root was removed) and lists that are still stale or
    missing.

  A response applied automatically changes the e-CF's state, so a later response held
  for the same e-CF then stays pending under the second bullet.

- **RV18. Revocation found later.** A response that was already applied is not
  re-checked when a later CRL lists its signer (our design; see Out of scope).

### E. Administration

- **RV19. Sources on the trusted-root form.** The form of a trusted root has a list of
  its revocation sources. Every user who can read the root sees the list (RV20). For
  each source it shows:
  - the CRL signer's subject, the URLs and any ignored URLs, the origin, and for
    `response` sources when the source was first seen;
  - the state (RV12), with `thisUpdate`, `nextUpdate`, the CRL number and the entry
    count;
  - the time of the last success, the time and error of the last attempt, and the count
    of consecutive failures.

  The form has these actions, for system administrators only:
  - "Download now" fetches the source at once and shows the result.
  - "Add source" creates a manual source. The administrator uploads the CRL signer's
    certificate (PEM or DER) and types one or more URLs. The upload is refused, with a
    message that names the certificate's subject and the reason, when the certificate is
    not a CA (`basicConstraints` `cA` true), when it is neither the root itself nor
    signed directly by the root's key, or when it has a keyUsage extension without
    `cRLSign`. The module keeps the certificate's subject and public key (RV5), not the
    certificate (our design; every measured hierarchy has two levels, Appendix B.1).
  - Archiving a source makes the job and the checks ignore it. Certificates that only an
    archived source covers then get `no_source`. An archived source is not created
    again.

  Adding a trusted root creates the sources of RV5.1 and requests their download at
  once. Deleting a root deletes its sources and their cached CRLs.

- **RV20. Access (R70a.2).** Only system administrators (`base.group_system`) can
  create, edit, archive or delete sources, or run "Download now". Accounting managers
  (`account.group_account_manager`) can read the sources, their revoked entries and
  their cached CRL attachments for the roots they can read: those of the companies they
  are allowed in, plus those of roots without a company (the same record rule as the
  roots). Invoicing users cannot read sources. They can read the revocation results on a
  review record of their company. The result lines copy the subjects, issuer and URLs,
  so they do not need access to the source. The cached CRL attachments are not public.
- **RV21. Alerts (our design).** A source alerts when it is stale or missing and its
  last download attempt failed. The module then schedules **one** activity on the
  source, with the root's name, the source URLs and the last error. The activity goes to
  the user who added the root, if that user is still active, still a system
  administrator, and allowed in the root's company. Otherwise it goes to the active
  system administrator with the lowest id who is allowed in the root's company, not
  counting the superuser account. For a root without a company, any company counts.
  While that activity is open, no other activity is created for the source. The next
  successful download marks it done. Accounting managers who can read the root see the
  source's failure state on the root form (RV19). Every failed download is also logged
  at warning level.

### F. Safety and tests

- **RV22. Where URLs come from.** The module downloads only from the URLs of sources.
  Sources come from root certificates that a system administrator uploaded, from
  administrators' manual entries, and from certificates in a response's path. A
  certificate gives a source only after the response has passed R69's checks and its
  path to an applicable root has verified under R70a.3, so its URLs were set by a CA
  under a trusted root. A certificate whose path does not verify never creates a source.
- **RV23. What goes into a request.** The request carries no data from the response, the
  buyer or the company, apart from what the URL itself contains. The User-Agent is a
  generic product string with no company data (our design).
- **RV24. Per company.** Sources, their cached CRLs and revoked entries, their
  visibility (RV20) and their alerts (RV21) follow the company of the root they belong
  to. A check for an e-CF of company _X_ uses only sources of _X_'s applicable roots
  (RV7). A source of company _X_'s root never serves company _Y_. A source of a root
  without a company serves every company. When the same root certificate is on two root
  records (R70a.6), each record has its own sources, downloaded separately (our design).
- **RV25. No live CAs in tests.** No test downloads from a real certification authority.
  Tests use a test CA that is generated at test time, and a fake HTTP server or patched
  transport that serves its CRLs (`standards/testing.md`).
- **RV26. Library.** Parsing CRLs, verifying their signatures and reading the
  distribution points use the `cryptography` package, which Odoo Community 19.0 already
  depends on. The test CA uses that package's certificate and CRL builders. No new
  dependency is added.
- **RV27. Upgrade.** When the module is upgraded on a database that already has trusted
  roots, the upgrade creates their sources under RV5.1 and requests their download.
  Responses received before the upgrade are not re-checked.

## Data

All names are ours. The implementation may choose other technical names.

**New models**

- _Revocation source_ (`l10n_do_ecf.revocation.source`):
  - links: trusted root (many2one to R70a's trusted-root model, required, deleted with
    the root); company (related to the root's company, stored; empty for a root without
    a company);
  - CRL signer: subject (text), public key (SubjectPublicKeyInfo, DER), SHA-256 of that
    key, may-sign-CRLs flag. No certificate is stored;
  - URLs: the ordered URL list (text, one per line) and the ignored URLs (text);
  - flags: origin (`root` / `response` / `manual`), active, refresh requested;
  - first seen: time, and the response that showed it (for origin `response`);
  - cached CRL: attachment (`ir.attachment`, `res_model` = this model, not public), its
    sha256 and size, the URL used, downloaded at, `this_update`, `next_update`, the CRL
    number (char, because a CRL number may have up to 20 octets) and the entry count;
  - attempts: last attempt at, last error kind, last error text (per URL), consecutive
    failures;
  - computed: state (RV12).

  Constraint: one source per (trusted root, CRL signer key hash, first URL), archived
  ones included. Record rule as for trusted roots (RV20).

- _Revoked entry_ (`l10n_do_ecf.revocation.entry`): source, serial number (lowercase hex
  without leading zeros, indexed), revocation date, reason code (RFC 5280 §5.3.1
  `CRLReason`, or empty). All rows of a source are replaced on each successful download.
  The largest list measured has 1,843 rows. Readable as its source.

**Extended models**

- R70a's _buyer response under review_ (`l10n_do_ecf.response`) gains:
  - the receipt time and the signing time, if they are not stored already;
  - the received XML, if it is not stored already, so that RV17 can read the path again.
    No certificate is copied out of it;
  - the snapshot of RV17: the e-CF document's DGII state, and the move's approval or
    delivery state;
  - revocation results: a one2many of lines with certificate subject, serial (hex),
    issuer subject, result (`revoked` / `stale` / `missing` / `no_source`), source URLs
    (text), revocation date, revocation reason, cached `nextUpdate` and last error;
  - an "accepted automatically" flag with its time (RV17).
- R70a's _trusted root_ gains: a one2many to its revocation sources. Nothing else.
  Intermediates are not stored (R70a.3).

**Scheduled action**: "Refresh e-CF revocation lists", hourly, active (RV8).

## Acceptance tests

**Shared setup.** The test-time script builds a test CA with the `cryptography` package.
All its values are fictional, and its hosts use the reserved `.test` top-level domain
(RFC 6761).

- _Companies_, as in `l10n_do_ecf` acceptance test 30: company A (RNC `199009001`) and
  company B "Segunda Ficticia SRL" (RNC `199009003`). Each has an accepted type-31 e-CF
  E310000000001 to partner "Comprador Ficticio", RNC `199009002`, `MontoTotal` 1280.00.
- _Users_: `admin_t`, a system administrator allowed in A and B; `mgr_a`, an accounting
  manager who is not a system administrator, allowed only in A; `inv_a`, an invoicing
  user allowed only in A.
- _Root_ "Test Root CA": RSA 2048, self-signed, `cA` true, keyUsage `keyCertSign` +
  `cRLSign`, valid 2026-01-01 to 2036-01-01. Its distribution point is
  `http://crl1.ca.test/root.crl`, `http://crl2.ca.test/root.crl`. Unless a test says
  otherwise, `admin_t` adds it to the trusted-root list with no company.
- _Issuing CA_ "Test Issuing CA": signed by Root, `cA` true, `pathLen` 0, keyUsage
  `keyCertSign` + `cRLSign`, valid 2026-01-01 to 2031-01-01. Its distribution point is
  `http://crl1.ca.test/root.crl`, `http://crl2.ca.test/root.crl`. It is never added to
  any list: it travels only in responses' `KeyInfo`.
- _Signer L_: signed by the Issuing CA, serial `0x1001`, subject `serialNumber`
  `199009002`, keyUsage `digitalSignature` + `nonRepudiation`, valid 2026-06-01 to
  2027-12-31. Its distribution point is `http://crl1.ca.test/issuing.crl`,
  `http://crl2.ca.test/issuing.crl`.
- _Signer M_: like L, serial `0x1002`.
- _Root CRL_: signed by Root, `thisUpdate` 2026-12-01 00:00, `nextUpdate` 2027-06-01
  00:00, CRL number 1, no entries.
- _Issuing CRL_: signed by the Issuing CA. Unless a test says otherwise, `thisUpdate`
  2026-12-01 03:00, `nextUpdate` 2026-12-02 03:00 (a 1-day window, as Novosit's), CRL
  number 10, one entry: serial `0x1002`, revoked 2026-11-03 10:00, reason
  `keyCompromise`.

A fake HTTP transport serves these files at their URLs. Times are UTC. The clock, which
gives the receipt time, is fixed at **2026-12-01 12:00** unless a test says otherwise.
Unless a test says otherwise, a response is an ACECF for company A's e-CF with `Estado`
1, signed by the named signer, with `KeyInfo` holding the signer and then the Issuing
CA, and a signing time one minute before the receipt time (for 2026-12-01 12:00 UTC,
`FechaHoraAprobacionComercial` `01-12-2026 07:59:00` in GMT-4). Every other R69 check
passes and the buyer has no pins. Every ACECF case answers HTTP 200. "Approved" means
the move's approval state becomes `approved`. "Review" means the response is stored in
`pending_review` with an activity on the move, and the move's approval state is
unchanged. "The cache of TV1" means TV1's setup and download have been run. All tests
run without network access (RV25).

1. **TV1 (RV5, RV8, RV9, RV11, RV12, RV19). First download.** `admin_t` adds Root. At
   once a source exists on Root with origin `root`, CRL signer "Test Root CA", URLs
   `crl1`/`crl2` `root.crl`, state `missing` and the refresh flag set. `admin_t` adds a
   manual source on Root by uploading the Issuing CA certificate with URLs
   `http://crl1.ca.test/issuing.crl` and `http://crl2.ca.test/issuing.crl`. Its CRL
   signer is "Test Issuing CA" with the SHA-256 of that CA's public key. Run the
   scheduled action. Both sources have used `crl1`, are `current`, and show the right
   `thisUpdate` and `nextUpdate`, entry counts 0 and 1, and a stored sha256. The issuing
   source has one revoked entry, `1002`.
2. **TV2 (RV1, RV7, RV13, RV14). Not revoked.** With the cache of TV1, post an ACECF
   signed by L. Approved. No review record and no activity are created, and no new
   source is created: L's distribution point matches the manual source and the Issuing
   CA's matches the root source.
3. **TV3 (RV1, RV4, RV14, RV16). Revoked signer.** With the cache of TV1, post an ACECF
   signed by M. Review. The review has one result line: subject with `serialNumber`
   199009002, serial `1002`, issuer "Test Issuing CA", result `revoked`, revocation date
   2026-11-03 10:00, reason `keyCompromise`. The move's activity says the signer's
   certificate was revoked. Repeat with the entry's reason set to `certificateHold`: the
   result is the same.
4. **TV4 (RV12, RV13, RV14). Stale CRL.** With the cache of TV1, fix the clock at
   2026-12-02 04:00, after the Issuing CRL's `nextUpdate` (signing time
   `01-12-2026 23:59:00`). The transport still serves the same file. Post an ACECF
   signed by L. Review, with result `stale` for L and cached `nextUpdate` 2026-12-02
   03:00. The issuing source has the refresh flag set.
5. **TV5 (RV9, RV11, RV13, RV21). CRL unreachable.** The transport refuses connections
   to `crl1.ca.test` and `crl2.ca.test`. Set up the two sources as in TV1 and run the
   action. Both sources are `missing`, with last error "connection error" for both URLs
   and one consecutive failure. Each source has one activity, assigned to `admin_t`. Run
   the action again: there are two consecutive failures and still one activity per
   source. Post an ACECF signed by L. Review, with result `missing` for L and for the
   Issuing CA certificate, and the last error shown.
6. **TV6 (RV17, RV21). Re-check after recovery.** Continue TV5: make the transport serve
   the files, and run the action at 2026-12-01 13:00. Both sources become `current` and
   their activities are marked done. The review from TV5 is marked
   `accepted automatically after the revocation check`, its activity is done, the move
   is approved, and the move's chatter has a note naming the ACECF, L's subject and the
   two refreshed CRL signers. Run TV5 and TV6 again with M as the signer: after
   recovery, the review stays `pending_review`, its result changes to `revoked`, and no
   chatter note is posted.
7. **TV7 (RV2, RV13). Revoked intermediate.** With the cache of TV1, serve a Root CRL
   (CRL number 2) that lists the Issuing CA certificate's serial. `admin_t` runs
   "Download now" on the root source. Post an ACECF signed by L. Review, with result
   `revoked` on the Issuing CA certificate. L itself is `clear` and has no line.
8. **TV8 (RV8). Due rules.** Set the clock to 2026-12-01 12:00.
   - (a) A source last downloaded at 2026-11-30 11:00, with `nextUpdate` 2026-12-04, is
     downloaded (more than 24 h since the last success).
   - (b) A source last downloaded at 2026-12-01 10:00, with `nextUpdate` 2026-12-01
     20:00, is skipped.
   - (c) A source last downloaded at 2026-12-01 10:00, with `nextUpdate` 2026-12-01
     13:30, is downloaded (less than 2 h left).
   - (d) A source last downloaded at 2026-12-01 10:00, with `nextUpdate` 2026-12-01
     11:00, is downloaded (already expired). If the transport still serves that same
     expired CRL, the source is downloaded again on the run at 13:00.
   - (e) A source last downloaded at 2026-12-01 11:30 that has the refresh flag set is
     downloaded.
9. **TV9 (RV9). Mirror failover and redirect.**
   - (a) `crl1` answers HTTP 404 and `crl2` serves the CRL. The source is `current`, the
     URL used is `crl2`, and the download counts as a success.
   - (b) `crl1` answers 301 to `http://mirror.other.test/issuing.crl`, which serves the
     CRL. The download succeeds through the redirect.
   - (c) A chain of 4 redirects fails, and so does a redirect to `ftp://`.
10. **TV10 (RV10). Rejected downloads keep the old cache.** With the cache of TV1, serve
    in turn each of the following as the Issuing CRL:
    - (a) a file that is not a CRL;
    - (b) a CRL signed by another key with the same issuer name;
    - (c) a CRL whose issuer is "Other CA";
    - (d) a CRL with CRL number 9;
    - (e) a CRL with a Delta CRL Indicator;
    - (f) a CRL with no `nextUpdate`;
    - (g) a CRL whose `thisUpdate` is 2026-12-01 12:10;
    - (h) a 12 MB body.

    Each attempt fails, with kind `parse`, `signature`, `issuer`, `rollback`,
    `unsupported`, `dates`, `dates` and "too large" respectively. In every case the
    cached CRL is still the one with CRL number 10, and the source stays `current`. Then
    serve a PEM-encoded CRL with CRL number 11. It is accepted.

11. **TV11 (RV5, RV13, RV17, RV22). Distribution point learnt from a response.** Start
    as TV1 without the manual source. Signer N, issued by the Issuing CA like L but with
    serial `0x1003`, has distribution point `http://crl3.ca.test/issuing-b.crl`, which
    no source has. Post an ACECF signed by N. Review, with result `missing` for N. A new
    source on Root exists with origin `response`, URL `crl3`, CRL signer "Test Issuing
    CA" (subject and key hash read from the Issuing CA certificate in `KeyInfo`), first
    seen 2026-12-01 12:00 with a link to this response, and the refresh flag set. The
    scheduled action has been woken. Posting a second ACECF signed by N creates no
    second source. Run the action, with `crl3` serving a CRL signed by the Issuing CA
    that does not list N. The first review is accepted automatically and the move is
    approved; the second stays pending (the e-CF's state changed, RV17). An ACECF signed
    by an untrusted certificate (self-signed, not pinned) whose distribution point is
    `http://crl4.ca.test/x.crl` creates no source.
12. **TV12 (RV5, RV7, RV13, RV17). No distribution point.** Start as TV1, but without
    the manual source. Signer P, issued by the Issuing CA like L but with serial
    `0x1004`, has no distribution point extension. Post an ACECF signed by P. Review,
    with result `no_source`, and no source is created. `admin_t` adds a manual source by
    uploading the Issuing CA certificate with URL `http://crl1.ca.test/issuing.crl`, and
    runs "Download now". The held review is not applied automatically (`no_source` is
    not eligible) and stays pending. A new ACECF signed by P is approved.
13. **TV13 (RV3). Pinned certificates.** Pin M's fingerprint on the buyer. With the
    cache of TV1, an ACECF signed by M → review with result `revoked`. Pin L as well.
    With the clock at 2026-12-02 04:00 (cache stale), an ACECF signed by L → approved,
    and the issuing source has the refresh flag set. With no cache at all (sources
    `missing`), an ACECF signed by pinned L → approved. A self-signed certificate with
    subject `serialNumber` 199009002, keyUsage `digitalSignature`, valid 2026-06-01 to
    2027-12-31, pinned on the buyer → approved, with no revocation lookup and no source
    created. Pinned M with only M in `KeyInfo` → approved, because there is no path and
    so no revocation check.
14. **TV14 (RV1). ARECF.** With the cache of TV1, deliver company A's e-CF to the fake
    buyer. The buyer returns an ARECF with `Estado` 0, signed by M, with M and the
    Issuing CA in `KeyInfo` and `FechaHoraAcuseRecibo` `01-12-2026 07:59:00`. The
    delivery state becomes `received_unverified`, and a review record has result
    `revoked`. Signed by L, the delivery state becomes `received`.
15. **TV15 (RV15). No download in the request path.** With the cache of TV1 and the
    clock at 2026-12-02 04:00, patch the transport to fail the test if it is called
    during the ACECF request. Post an ACECF signed by L. The transport is not called.
    Review, with result `stale`.
16. **TV16 (RV19, RV20). Access.** With the cache of TV1:
    - (a) `mgr_a` can read both sources of Root, their revoked entries and the cached
      CRL attachment. Creating a source, editing its URLs, archiving it, deleting it and
      running "Download now" each raise an access error.
    - (b) `inv_a` cannot read a source or its attachment (access error). `inv_a` can
      read the result lines of TV3's review for company A.
    - (c) `admin_t` can create a manual source and run "Download now".
17. **TV17 (RV17). Re-check limits.** Each case starts like TV5 (sources `missing`) and
    ends with the transport serving the files and a run of the action.
    - (a) A review whose receipt time is 2026-11-01 12:00 (signing time
      `01-11-2026 07:59:00`). With the run at 2026-12-01 12:00 (exactly 30 days later)
      it is applied. In a second run of the case, the run is at 2026-12-02 12:01 (more
      than 30 days later), and the transport serves an Issuing CRL with CRL number 11,
      `thisUpdate` 2026-12-02 03:00 and `nextUpdate` 2026-12-03 03:00, which does not
      list L. The review is not re-evaluated and stays unchanged.
    - (b) An ACECF signed by L is held. Before the run, a user accepts a different held
      response for the same e-CF with `Estado` 2, so the approval state becomes
      `refused`. After the run, L's review stays pending, its result lines show `clear`,
      and it notes that the revocation check now passes. The move stays `refused`.
    - (c) Two ACECF for the same e-CF are held: one with `Estado` 1 received at 12:00,
      one with `Estado` 2 received at 12:10. After the run the first is applied (the
      move is approved) and the second stays pending.
    - (d) A review that has a `missing` reason for L and a `no_source` reason for the
      Issuing CA certificate is not applied.
18. **TV18 (RV7, RV13, RV20, RV21, RV24). Per company.** A second system administrator,
    `admin_b`, is allowed only in B. The test makes sure that `admin_t` is the only
    other active system administrator allowed in B. `admin_t` adds Root with company A
    (record `Root_A`), and `admin_b` adds Root with company B (record `Root_B`). Each
    record has its own `root.crl` source, with company A and company B. `admin_t` adds
    the manual issuing source on `Root_A`. Run the action.
    - (a) An ACECF signed by L for company A's e-CF → approved. An ACECF signed by L for
      company B's e-CF (`RNCEmisor` `199009003`) → review with result `missing` for L. A
      new source for `issuing.crl` is created on `Root_B`, with company B. `Root_A`'s
      sources are unchanged.
    - (b) `mgr_a` sees `Root_A`'s sources and none of `Root_B`'s.
    - (c) With the transport refusing all connections, the alert activities of
      `Root_A`'s sources go to `admin_t` and those of `Root_B`'s sources go to
      `admin_b`. Archive `admin_b`, mark the open activities done, and run the action
      again. `Root_B`'s new alerts go to `admin_t`.
    - (d) Remove both roots and add Root once with no company. After the manual issuing
      source is added and downloaded, ACECF signed by L for A and for B are both
      approved, and no further source is created.
19. **TV19 (RV2, RV5, R70a.3). No stored intermediates.** With the cache of TV1 and
    after TV2, the trusted-root list holds only Root. No trusted root and no source
    holds the Issuing CA's certificate. The manual source holds only its subject, public
    key and key hash. An ACECF signed by L with only L in `KeyInfo` → review (R70a.3: no
    path), with no revocation result lines and no source created.
20. **TV20 (RV4). Times.** With the cache of TV1:
    - (a) An ACECF signed by M with `FechaHoraAprobacionComercial` `01-11-2026 08:00:00`
      (2026-11-01 12:00 UTC, before M's revocation date of 2026-11-03 10:00), received
      at 2026-12-01 12:00 → review with result `revoked`.
    - (b) Received at 2026-12-02 02:59:59 (the Issuing CRL is still current), an ACECF
      signed by L → approved. Received at 2026-12-02 03:00:00 (equal to `nextUpdate`) →
      review with result `stale`.
21. **TV21 (RV19). Adding a manual source.** On Root's form, `admin_t` uploads, as the
    CRL signer of a new manual source:
    - (a) L's certificate → refused: the message names L's subject and says it is not a
      CA;
    - (b) a CA certificate "Other Issuing CA" signed by another root "Other Root" →
      refused: not signed by this root;
    - (c) a CA certificate signed by Root with keyUsage `keyCertSign` only → refused: it
      may not sign CRLs;
    - (d) Root's own certificate → accepted;
    - (e) the Issuing CA certificate → accepted.

    Nothing is stored for the refused uploads.

22. **TV22 (RV27). Upgrade.** On a database where Root was added before this feature was
    installed (no sources), run the upgrade step. A source on Root for `root.crl` exists
    with the refresh flag set. A review recorded before the upgrade has no revocation
    result lines and is not re-checked.

## Integrations

- **CRLs**: RFC 5280 §5 (CRL profile), §4.2.1.13 (CRL Distribution Points), §5.3.1
  (reason codes), §6.3 (CRL validation, from which RV10 takes a subset). The CRLs are
  fetched over HTTP GET as RFC 5280 §4.2.1.13 describes, and HTTP redirects follow RFC
  9110 §15.4.
- **OCSP** (RFC 6960) is **not used**. Every authority measured publishes CRLs, and the
  maintainer asked for CRLs. Appendix B records what the OCSP responders did, for QV6.
- Endpoints: those of Appendix B, but none is built into the module. They come from the
  certificates (RV5).

## Out of scope

- OCSP, OCSP stapling, and delta CRLs (QV6).
- Indirect CRLs, partitioned CRLs (`reasons`), and LDAP distribution points (RV6).
- Manual sources for CRL signers more than one level below the root (RV19). Such CAs are
  covered through the distribution points their certificates carry (RV5.2).
- Re-checking responses that were already applied when a later CRL lists their signer
  (RV18). One could add a weekly report of applied responses whose signer is now
  revoked. That would be a separate issue.
- Revocation checks for the certificate used to obtain an inbound token (R70). The token
  only lets a caller post documents signed by the same certificate, and those documents
  are checked here.
- Revocation checks on supplier e-CF signatures in `l10n_do_ecf_receiver` (receiver Q4).
  The cache and the sources are reusable there.
- Shipping the Dominican authorities' roots or CRL URLs as default data. The
  maintainer's decision of 2026-11-26 keeps the trusted list empty by default. Appendix
  B is for administrators and reviewers, not for data files.
- Checking the certificate of the company's own signing key.

## Open questions

Each open question states the default this spec takes until the maintainer decides.
Decided questions keep their numbers so that earlier references still resolve.

- **QV1. Buyer identity in the certificate. Settled by R70a.9** (maintainer decision,
  2026-11-30, option A). The first version asked whether the CA-chain branch could ever
  match certificates that carry a person's cédula in `serialNumber`. R70a.9 now accepts
  the RNC in `organizationIdentifier` or as a bare `serialNumber`. This spec follows
  R70a.9 through RV1 and adds nothing to it.
- **QV2. Hourly job instead of strictly daily. Decided: option A** (2026-11-30). An
  hourly job downloads each CRL at least once a day, again within 2 hours before its
  `nextUpdate`, and after `nextUpdate` until a fresh list arrives (RV8).
- **QV3. Automatic acceptance after a re-check. Decided: option A** (2026-11-30). A held
  response is applied automatically when a refreshed CRL shows that its signer is not
  revoked, but only if the e-CF's state has not changed since, the response is at most
  30 days old, and it was held only because of a missing or stale CRL. A chatter note is
  written. Anything else stays in review (RV17).
- **QV4. Pinned certificates and stale lists. Decided: option A** (2026-11-30). For a
  pinned certificate, only a positive `revoked` goes to review. A stale or missing CRL
  does not hold it. The CA-chain branch keeps "stale or missing → review" (RV3, RV1).
- **QV5. CRL signature algorithms (default not yet confirmed by the maintainer).**
  Avansi's legacy issuing CA ("AVANSI CERTIFICADOS DIGITALES") and its root sign their
  CRLs with SHA-1 RSA, and the intermediate certificate itself is SHA-1 signed. Default:
  CRL signatures are accepted on the same terms as the certificate signatures that
  R70a.3 verifies (RV10.3). R70a names no list of algorithms, so in practice that is
  every algorithm the `cryptography` package verifies for certificates, SHA-1 RSA
  included. If R70a later rejects SHA-1, the same rule rejects SHA-1 CRLs, and the
  Avansi legacy hierarchy cannot be trusted at all. It has no revoked entries and is
  probably no longer issuing. Its successor ("VIAFIRMA QUALIFIED CERTIFICATES", 2023)
  uses SHA-256. Alternative: refuse SHA-1 for CRLs now (kind `signature`).
- **QV6. OCSP.** It is not needed today, because every measured authority has CRLs.
  Thomas Signe Copel publishes no Dominican root, so its revocation services are
  unknown. If an authority ever publishes only OCSP, the equivalent would work like
  this. A per-signer OCSP answer would be fetched by the scheduled job for each
  certificate in a held response. It would be cached until its `nextUpdate`, or for 1
  hour if it has none. `good` would count as `clear`, `revoked` as `revoked`, and
  `unknown` or no answer as `missing`. Held responses would be re-checked as in RV17. A
  check would still never call OCSP in the request path. Two warnings come from the
  measurements. The Uanataca-run responders (Cámara de Comercio, Novosit, ABA) answer
  `good` for a serial that was never issued. Viafirma's, OGTIC's and inDenova's answer
  `revoked`, or `certificateHold`. So `good` proves only "not revoked", never that the
  certificate exists. Default: no OCSP.
- **QV7. Measurement repeat.** This spec measured each list once or twice within about
  15 minutes on 2026-11-30. Publication frequency was inferred from `thisUpdate` and
  from the published policies, where they could be read. The Viafirma policy states that
  its CRLs are issued every 96 hours with at most 4 days latency. Its list was issued
  about 3 hours before the fetch. Default: RV8's rules do not depend on the frequency.
  Someone could repeat the measurement for a week before release to confirm the windows.
- **QV8. The CRL signer's key on a source.** R70a.3 keeps intermediates off the root
  list and builds paths only from `KeyInfo`. To verify a downloaded CRL, the job needs
  the key of the CA that signed it, and for an issuing CA's CRL that is an
  intermediate's key. Default: a source keeps the CRL signer's subject and public key
  (not its certificate), only to verify that source's CRLs. It never anchors or
  completes a path (RV2, RV5), and TV19 checks this. Alternative: keep only the raw CRL
  and verify its signature at check time with the intermediate from the response's
  `KeyInfo`. That stores no key, but the job could then no longer reject forged or
  rolled-back CRLs at download time (RV10.3, RV10.7). A forged CRL with a very high CRL
  number could then block genuine updates.
- **QV9. `no_source` and the automatic re-check.** The decision of QV3 covers responses
  held "only because of a missing or stale CRL". This spec reads `no_source` (no source
  covers the certificate at all) as a configuration gap rather than a missing CRL. It
  needs an administrator to add a manual source, so a user also decides the held
  response (RV17, TV12). Default: `no_source` is not eligible. Alternative: once a
  manual source covering the certificate is downloaded, treat `no_source` like
  `missing`.

## Appendix B. Dominican accredited certification authorities, measured 2026-11-30

The source is INDOTEL's register of certification entities, read on 2026-11-30. Times
are UTC. "Window" means `nextUpdate − thisUpdate`. Every URL was fetched with a plain
GET. Sources and hashes are in `specs/_sources/l10n_do_ecf_revocation.md`. The values
are for administrators and reviewers. They are **not** default data (see Out of scope).

### B.1 Authorities and their published hierarchies

| Authority (INDOTEL register)          | Root (SHA-256 of the DER certificate, first 16 hex)                                                                | Issuing CA(s) for end-entity certificates                                                                                                                | Where the CA certificates are published                                                               |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Avansi SRL (trades as Viafirma)       | AVANSI CERTIFICACION (`6820b7514b2438c2`, SHA-1, 2012–2042); VIAFIRMA QTSP ROOT CA (`00378d7583d92812`, 2019–2044) | AVANSI CERTIFICADOS DIGITALES (legacy); VIAFIRMA QUALIFIED CERTIFICATES 2021 (under Avansi root); VIAFIRMA QUALIFIED CERTIFICATES 2023 (under QTSP root) | `https://cps.viafirma.do/` (INDOTEL's link `www.avansi.com.do/certificados` redirects to viafirma.do) |
| Cámara de Comercio y Producción de SD | digifirma CA Raíz (`4f26113cb37ff087`, 2021–2046)                                                                  | digifirma CA Subordinada 1                                                                                                                               | `https://digi.camarasantodomingo.do/informacion-adicional/certificados-raiz/`                         |
| OGTIC                                 | OGTIC ROOT CA (`73dc22d876cce886`, 2021–2046)                                                                      | OGTIC QUALIFIED CERTIFICATES                                                                                                                             | `https://ca.ogtic.gob.do/`                                                                            |
| Lleidanet Dominicana                  | Certification Authority Root Indenova SL (`b837261c5c789a22`, 2021–2041)                                           | inDenova SUB CA 003                                                                                                                                      | `https://certs.esigna.es/root/ca_root_indenova_sl.crt`, profile document on lleida.net                |
| Novosit SRL                           | UANATACA ROOT 2016 (`44607b3d0ebd0d2b`, 2016–2041)                                                                 | NOVOSIT CA1                                                                                                                                              | `https://novofirma.com/RootCertificate`                                                               |
| Thomas Signe Copel                    | not published (INDOTEL gives no download link)                                                                     | unknown                                                                                                                                                  | —                                                                                                     |
| ABA (Asociación de Bancos Múltiples)  | UANATACA ROOT 2016 (same root as Novosit)                                                                          | ABA CA1                                                                                                                                                  | `https://firmadigital.aba.org.do/` (certificate linked from the page's script)                        |
| Digito Financial Technology Group     | Digito Root CA (`a855459dccb649db`, 2026–2046)                                                                     | Digito Issuing CA DO 02                                                                                                                                  | `https://digito.do/` (links to `pki.digito.do/CAs/…`)                                                 |

Note: two authorities, Novosit and ABA, share the UANATACA ROOT 2016 root. Trusting that
root trusts every CA under it, including non-Dominican ones. R70a.3 accepts only
self-issued CA certificates as anchors, so an administrator cannot trust only the two
intermediates. The buyer-identity rule of R70a.9 still limits which leaves under that
root are trusted for a given buyer.

### B.2 Revocation information carried by the CA certificates

| Issuing CA                           | Its CRL Distribution Points (the parent's CRL)                                                            | Its AIA OCSP                                                         |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| AVANSI CERTIFICADOS DIGITALES        | `http://crl.avansi.com.do/avansiroot.crl`, `http://crl2.avansi.com.do/avansiroot.crl`                     | `http://ocsp.avansi.com.do`                                          |
| VIAFIRMA QUALIFIED CERTIFICATES 2021 | `http://crl.viafirma.do/rootca.crl`, `http://crl2.viafirma.do/rootca.crl`                                 | `http://ocsp.viafirma.do`                                            |
| VIAFIRMA QUALIFIED CERTIFICATES 2023 | `http://crl.viafirma.do/viafirmaqtsproot.crl`, `http://crl2.viafirma.do/viafirmaqtsproot.crl`             | none (caIssuers only)                                                |
| digifirma CA Subordinada 1           | `http://crl1.camarasantodomingo.do/public/pki/crl/arl_ccpsd.crl`, `http://crl2.…/arl_ccpsd.crl`           | none                                                                 |
| OGTIC QUALIFIED CERTIFICATES         | `http://crl.ogtic.gob.do/ogticroot.crl`                                                                   | `http://ca.ogtic.gob.do/ocsp`                                        |
| inDenova SUB CA 003                  | `http://crl.esigna.es/root/ca_root_indenova_sl.crl`, `http://crl1.esigna.es/root/ca_root_indenova_sl.crl` | `http://ocsp2.esigna.es`                                             |
| NOVOSIT CA1                          | `http://crl1.uanataca.com/public/pki/crl/arl_uanataca.crl`, `http://crl2.…/arl_uanataca.crl`              | `http://ocsp1.uanataca.com/public/pki/ocsp/`, `http://ocsp2.…/ocsp/` |
| ABA CA1                              | same as NOVOSIT CA1                                                                                       | same as NOVOSIT CA1                                                  |
| Digito Issuing CA DO 02              | `http://crl.digito.do/CRLs/DigitoRootCA.crl`                                                              | none (caIssuers only)                                                |

No root certificate carries a distribution point, except Digito Root CA, which points to
its own CRL.

### B.3 CRLs of the issuing CAs (these cover end-entity certificates)

| Issuing CA                           | URL(s)                                                                       | How the URL was found                                | HTTP                                 | Size     | Entries | thisUpdate       | Window         |
| ------------------------------------ | ---------------------------------------------------------------------------- | ---------------------------------------------------- | ------------------------------------ | -------- | ------- | ---------------- | -------------- |
| VIAFIRMA QUALIFIED CERTIFICATES 2023 | `http://crl.viafirma.do/viafirmaqtspsubca008.crl`, `http://crl2.…`           | Viafirma tax-certificate policy §2.2                 | 200, 0.25 s                          | 89,988 B | 1,843   | 2026-11-30 00:59 | 4 days         |
| VIAFIRMA QUALIFIED CERTIFICATES 2021 | `http://crl.viafirma.do/viafirmasubca.crl`, `http://crl2.…`                  | Viafirma CPS v3.0                                    | 200, 0.15 s                          | 2,438 B  | 34      | 2026-11-30 00:59 | 4 days         |
| AVANSI CERTIFICADOS DIGITALES        | `http://crl.avansi.com.do/avansisub.crl`, `http://crl2.…`                    | Viafirma CPS v3.0                                    | 301 → firmaprofesional.com, then 200 | 504 B    | 0       | 2026-11-29 20:48 | 7 days (SHA-1) |
| digifirma CA Subordinada 1           | `http://crl1.camarasantodomingo.do/public/pki/crl/CCPSD.crl`                 | Cámara's root-certificates page                      | 200, 0.19 s                          | 35,132 B | 992     | 2026-11-30 03:33 | 7 days         |
| digifirma (legacy "MasterCRL")       | `http://list.camarasantodomingo.do:8080/ca/ee/ca/getCRL?…`, `http://list2.…` | Cámara's root-certificates page                      | timeout (12 s)                       | —        | —       | —                | —              |
| OGTIC QUALIFIED CERTIFICATES         | `http://crl.ogtic.gob.do/ogticqualifiedcertificates.crl`, `http://crl2.…`    | OGTIC policy CP-OGTIC-C-SW                           | 200, 0.58 s                          | 71,661 B | 1,358   | 2026-11-30 00:59 | 4 days         |
| inDenova SUB CA 003                  | `http://crl.esigna.es/sub/indenova_pki_003.crl`, `http://crl1.…`             | Lleidanet certificate-profile document               | 200, 0.48 s                          | 27,996 B | 698     | 2026-11-30 03:28 | 1 day          |
| NOVOSIT CA1                          | `http://crl1.uanataca.com/public/pki/crl/novosit.crl`, `http://crl2.…`       | **probed** (not found in a readable public document) | 200                                  | 1,674 B  | 24      | 2026-11-30 03:33 | 1 day          |
| ABA CA1                              | `http://crl1.uanataca.com/public/pki/crl/ABACA1.crl`, `http://crl2.…`        | **probed** (not found in a readable public document) | 200                                  | 2,025 B  | 34      | 2026-11-29 21:58 | 1 day          |
| Digito Issuing CA DO 02              | `https://crl.digito.do/CRLs/DigitoIssuingCADO02.crl` (also over http)        | link on digito.do                                    | 200, 0.40 s                          | 2,974 B  | 56      | 2026-11-30 01:53 | 3 days         |

Every CRL in B.3 and B.4 was verified against its issuing CA's certificate with
`openssl crl -CAfile` (OpenSSL 3.0.2), and every one verified, including the SHA-1 ones.
That also confirms the two probed URLs. None has an Issuing Distribution Point or a
Delta CRL Indicator. The mirror URLs (`crl2`, `crl1`) served byte-identical files. Real
end-entity certificates were not collected, because they belong to real people and
companies. Whether a given end-entity certificate names exactly these URLs in its
distribution points is therefore taken from the authorities' policies (Viafirma, OGTIC,
Lleidanet) or inferred (others). RV5 does not depend on it, because it reads the URLs
from each certificate.

### B.4 CRLs of the roots (these cover the intermediate CAs)

| Root                                     | URL                                                                       | Size    | Entries | thisUpdate       | Window           |
| ---------------------------------------- | ------------------------------------------------------------------------- | ------- | ------- | ---------------- | ---------------- |
| AVANSI CERTIFICACION                     | `…avansi.com.do/avansiroot.crl` = `…viafirma.do/rootca.crl` (same file)   | 774 B   | 0       | 2026-11-12 10:59 | 180 days (SHA-1) |
| VIAFIRMA QTSP ROOT CA                    | `…viafirma.do/viafirmaqtsproot.crl` = `qtsp.viafirma.com/tsp/root_ca.crl` | 827 B   | 1       | 2026-07-08 11:24 | 180 days         |
| digifirma CA Raíz                        | `…camarasantodomingo.do/public/pki/crl/arl_ccpsd.crl`                     | 816 B   | 0       | 2026-10-07 09:49 | 180 days         |
| OGTIC ROOT CA                            | `crl.ogtic.gob.do/ogticroot.crl` (crl2 also answers)                      | 768 B   | 0       | 2026-07-08 11:14 | 180 days         |
| Certification Authority Root Indenova SL | `crl.esigna.es/root/ca_root_indenova_sl.crl`                              | 1,024 B | 0       | 2026-04-23 15:30 | 365 days         |
| UANATACA ROOT 2016                       | `…uanataca.com/public/pki/crl/arl_uanataca.crl`                           | 825 B   | 0       | 2026-10-22 16:27 | 180 days         |
| Digito Root CA                           | `crl.digito.do/CRLs/DigitoRootCA.crl`                                     | 934 B   | 5       | 2026-06-30 16:25 | 365 days         |

### B.5 OCSP responders (for QV6; not used by this spec)

Each responder was queried with `openssl ocsp`, without a nonce. The query used either a
serial number that the same authority's CRL lists as revoked, or the authority's own
intermediate certificate.

| Responder                                             | Revoked serial from the CRL                       | Never-issued serial `0x1234567890ABCDEF` | Response validity |
| ----------------------------------------------------- | ------------------------------------------------- | ---------------------------------------- | ----------------- |
| `http://ocsp.viafirma.do/ocsp008` (2023 CA)           | `revoked`, same date as the CRL                   | `revoked` (`certificateHold`)            | not stated        |
| `https://ocsp.viafirma.do/ocsp` (in policy)           | HTTP 503                                          | —                                        | —                 |
| `http://ocsp.viafirma.do` (2021 CA)                   | `revoked`, same date as the CRL                   | —                                        | —                 |
| `http://ocsp1.camarasantodomingo.do/public/pki/ocsp/` | `revoked`, same date as the CRL                   | `good`                                   | 1 hour            |
| `http://ca.ogtic.gob.do/ocsp`                         | `revoked`, same date as the CRL                   | `revoked` (`certificateHold`)            | not stated        |
| `http://ocsp2.esigna.es`                              | `revoked`, same date as the CRL                   | `revoked`                                | 15 minutes        |
| `http://ocsp1.uanataca.com/public/pki/ocsp/`          | NOVOSIT CA1 certificate: `good`                   | `good` (issuer NOVOSIT CA1 and ABA CA1)  | 1 hour            |
| `http://ocsp.avansi.com.do`                           | AVANSI CERTIFICADOS DIGITALES certificate: `good` | —                                        | 5 minutes         |
| `http://qtsp.viafirma.com/ocsp`                       | VIAFIRMA TSA SUB CA certificate: `unknown`        | —                                        | 5 minutes         |
