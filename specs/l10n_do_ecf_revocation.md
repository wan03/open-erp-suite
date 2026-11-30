---
module: l10n_do_ecf
status: ready
spec_session: 4e798943-986a-498b-a619-e48225e5c6fe
date: 2026-11-30
---

# Revocation checks for trusted signers of buyer responses (CRL)

## Purpose

`l10n_do_ecf` R70a lets a signed ACECF (commercial approval) or ARECF (receipt) from a
buyer change an e-CF's state when its certificate is trusted for the buyer. One way to
be trusted is a certificate whose subject `serialNumber` equals the e-CF's
`RNCComprador` and that chains to a root on the database's list of trusted certification
authorities. A certificate can chain correctly and still have been revoked by its
authority, for example after its key leaked. This spec adds the missing check. A
scheduled job downloads and caches the certificate revocation lists (CRLs) that the
Dominican accredited authorities publish. A response is trusted through a CA chain only
if every certificate in the chain is checked against a current CRL and none is listed.
When a certificate is revoked, or its CRL is stale or missing, the response goes to
`pending_review` as R70a describes.

Users: the company's accounting manager adds trusted authorities and watches the
revocation lists. Invoicing users see why a response is waiting for review.

### Relation to `specs/l10n_do_ecf.md`

This spec extends `l10n_do_ecf` (R70a, R65, R100, R102). It does not create a new
module. To keep the numbers apart from that spec's, requirements here are **RV1…RV27**,
acceptance tests **TV1…TV17**, and open questions **QV1…QV7**. "(our design)" marks
behaviour that no allowed source prescribes and that we chose. The daily download, the
CRL cache and the `pending_review` outcome follow the maintainer's direction of
2026-11-28 (issue #33).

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

The 1-day windows matter. A job that downloads once a day at a fixed hour would hold an
expired CRL for most of the day, and every response would go to review. RV8 therefore
downloads each list at least daily, as the maintainer asked, and also again whenever it
is about to expire (QV2).

### Terms

| Term               | Meaning                                                                                                                                                                |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CRL                | Certificate revocation list (RFC 5280 §5): a list, signed by a CA, of the serial numbers of the certificates it has revoked, with `thisUpdate` and `nextUpdate` times. |
| Distribution point | The URLs in a certificate's CRL Distribution Points extension (RFC 5280 §4.2.1.13), where the CRL that covers that certificate is published.                           |
| Trusted authority  | An entry on R70a's database-wide list of trusted certification authorities (a root certificate added by an administrator).                                             |
| Path               | The chain R70a builds for a signer: signer certificate → zero or more intermediate CA certificates → the trusted authority's certificate.                              |
| Revocation source  | Our record for one CRL: the CA certificate that issues it, the ordered URLs it is published at, and the last CRL downloaded from them (RV5).                           |
| Current            | A cached CRL is current at time _t_ when `thisUpdate` ≤ _t_ + 5 minutes and _t_ < `nextUpdate`.                                                                        |
| Stale              | A cached CRL whose `nextUpdate` is at or before the time of the check.                                                                                                 |
| Revocation-clear   | Every checked certificate of a path has a current CRL from its issuer, and no such CRL lists it (RV14).                                                                |

## Behaviour

### A. Which responses and certificates are checked

- **RV1. Where the check applies.** The check runs on every ACECF received at the
  approval service (R68–R70) and every ARECF returned by a buyer (R65) whose signer R70a
  would trust through the **CA-chain branch**: the subject `serialNumber` equals
  `RNCComprador` and the path to a trusted authority verifies. Such a signer is trusted
  only if its path is also revocation-clear. Otherwise the response is handled exactly
  like an untrusted one under R70a, with the reasons of RV14 recorded. An ACECF is kept
  in `pending_review` with an activity on the move, and the module still answers
  HTTP 200. An ARECF gives the delivery state `received_unverified`.
- **RV2. Which certificates are checked.** The check covers each certificate of the path
  except the trusted authority's own certificate: the signer certificate and every
  intermediate CA certificate. The trusted authority's certificate is the trust anchor.
  An administrator distrusts it by removing it from the list, not through a CRL (RFC
  5280 §6.1).
- **RV3. The fingerprint branch (our design).** When R70a trusts the signer because its
  SHA-256 fingerprint is on the buyer's list, and the signer's path also verifies to a
  trusted authority, the module looks up the issuer's CRL in the cache. If a current
  cached CRL lists the signer, the response goes to `pending_review` with reason
  `revoked`. A stale or missing CRL does **not** block the fingerprint branch, because a
  user explicitly trusted that certificate. A pinned certificate that does not chain to
  a trusted authority, such as a self-signed one, gets no revocation check. When a
  signer qualifies under both branches, this rule (RV3) is the one applied. (QV4)
- **RV4. Time of the check (our design).** The check runs at the moment the module
  receives the response, by the server's UTC clock. The signing time written in the
  document (`FechaHoraFirma`) is not used, because the signer writes it and could
  backdate it. A certificate whose serial number is on a current CRL counts as revoked
  whatever its revocation date and reason code, including `certificateHold` (code 6).
- **RV5. Revocation sources.** A revocation source holds one issuing CA certificate, an
  ordered list of one or more URLs, an origin (`automatic` or `manual`), an active flag
  and the cached CRL (RV11). Sources are database-wide, like the trusted-authority list,
  and each belongs to the trusted authority whose path contains its issuer. Sources are
  created in two ways:
  1. **Automatically**, from the distribution points of: each intermediate CA
     certificate known for a trusted authority, when the authority or the intermediate
     is added; and each certificate checked under RV13. One distribution point (all its
     `fullName` URIs, in the order the certificate lists them) gives one source. Two
     certificates with the same issuer that list the same URIs share one source.
  2. **Manually**, by a manager (RV20), who picks the issuing CA certificate and types
     the URLs. Manual sources serve two purposes. They cover CAs whose certificates
     carry no usable distribution point. They also let a manager pre-load the list of an
     issuing CA before any of its certificates has been seen (Appendix B.3 gives the
     measured URLs). Without that, the first response under each issuing CA is held as
     `missing` until the next refresh (RV13, RV17). A certificate's own distribution
     point that shares a URL with a manual source uses that source (RV7), and no
     automatic duplicate is created.
- **RV6. Usable URLs.** Only `http://` and `https://` URIs are used. Other schemes, such
  as `ldap://` and `file://`, are ignored and listed on the source as ignored. A
  distribution point that has `cRLIssuer` or `reasons` set is ignored, because indirect
  and partitioned CRLs are not supported (our design; no measured authority uses them).
- **RV7. Which source covers a certificate.** A source covers certificate _C_ when it is
  active, its issuing CA certificate is _C_'s issuer in the verified path, and either it
  shares at least one URL with _C_'s usable distribution points, or _C_ has no usable
  distribution point and the source is manual.

### B. Downloading and caching

- **RV8. Scheduled refresh.** A scheduled action, "Refresh e-CF revocation lists", runs
  every hour (our design, QV2). On each run it downloads each active source that is
  **due**. A source is due when any of these holds:
  1. it has never been downloaded successfully;
  2. its last successful download is 24 hours old or older (the maintainer's daily
     download);
  3. its cached `nextUpdate` is less than 2 hours away, or has already passed;
  4. a refresh has been requested for it (RV13, RV19).

  Sources that are not due are skipped. Each list is therefore downloaded at least once
  a day, and again in the 2 hours before it expires and on every run after it has
  expired, until a newer CRL appears. Managers can change the action's interval as for
  any scheduled action. A run handles every due source even if some of them fail.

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
  2. its issuer name equals the subject of the source's issuing CA certificate
     [`issuer`];
  3. its signature verifies with that CA certificate's public key, using an algorithm
     that R70a accepts for certificate signatures [`signature`];
  4. if that CA certificate has a key-usage extension, the extension includes `cRLSign`
     [`signature`];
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
  - `missing`: _C_'s distribution points match no source, active or archived. The module
    creates the source (RV5.1), requests a refresh and wakes the scheduled action to run
    as soon as possible. The same result is given when an active covering source exists
    but has no cached CRL.
  - `stale`: every covering source with a cached CRL is stale. The module also requests
    a refresh for those sources.
  - `revoked`: a current covering CRL lists _C_'s serial number. The module records the
    revocation date and reason code.
  - `clear`: at least one covering CRL is current and no current covering CRL lists _C_.

  When results conflict, `revoked` wins over everything else, and `clear` wins over
  `stale` and `missing`.

- **RV14. Outcome.** A path is revocation-clear only if every checked certificate is
  `clear`. Otherwise the response is handled as RV1 says. Its review record lists, for
  each certificate that is not `clear`: the certificate's subject, its serial number in
  hex, its issuer, the result, the source URLs, and one of these details:
  - for `revoked`, the revocation date and reason;
  - for `stale`, the cached `nextUpdate`;
  - for `missing`, the last download error, if there is one.

  The activity of R70a names the reason in plain words. For example: "the signer's
  certificate was revoked on 03-11-2026", "the revocation list of _issuer_ is out of
  date", "no revocation list of _issuer_ could be downloaded", "_issuer_ publishes no
  revocation list".

- **RV15. No downloads during a check (our design).** A check reads only the cache. It
  never downloads anything while a buyer's request is being answered. It can only
  request a refresh (RV13). This keeps the response time of the approval service
  bounded, and stops an incoming post from making the server fetch URLs at that moment.
- **RV16. The buyer is not told.** Revocation outcomes never change the HTTP answer to
  the buyer: R70a's HTTP 200 and R70b's opaque refusals stay as they are. The specific
  reason is only stored and logged.

### D. Re-checking responses held for a stale or missing list

- **RV17. Automatic re-check (our design, QV3).** When a source is refreshed
  successfully, the module re-evaluates each response in `pending_review` that meets all
  of these:
  - all of its recorded reasons are `stale` or `missing`;
  - at least one of those reasons concerns this source;
  - the response is 30 days old or younger.

  It reruns RV13 and RV14 on the stored path, using the time of the re-check. It only
  uses CRLs whose `nextUpdate` is after the time the response was received. Then:
  - If the path is now revocation-clear, and the e-CF's approval or delivery state has
    not changed since the review was created, the module applies the response as if a
    user had accepted it (R70a). It marks the review "accepted automatically after the
    revocation check" with the time, and marks the activity done with that note.
  - If a certificate is now `revoked`, the review stays pending and its reason becomes
    `revoked`.
  - Anything else leaves the review unchanged.

- **RV18. Revocation found later.** A response that was already applied is not
  re-checked when a later CRL lists its signer (our design; see Out of scope).

### E. Administration

- **RV19. Sources on the trusted-authority form.** The form of a trusted authority has a
  list of its revocation sources. For each source it shows:
  - the issuer's subject, the URLs and any ignored URLs, and the origin;
  - the state (RV12), with `thisUpdate`, `nextUpdate`, the CRL number and the entry
    count;
  - the time of the last success, the time and error of the last attempt, and the count
    of consecutive failures.

  The form has these actions:
  - "Download now" fetches the source at once and shows the result.
  - "Add source" creates a manual source.
  - Archiving a source makes the job and the checks ignore it. Certificates that only an
    archived source covers then get `no_source`. An archived automatic source is not
    created again.

  Adding a trusted authority, or an intermediate certificate to it, creates the
  automatic sources of RV5.1 and requests their download at once.

- **RV20. Access.** Only users of the accounting-manager group (R100) can create, edit,
  archive or download sources. Invoicing users can read the revocation reasons on a
  review record. The cached CRL attachments are not public. They are readable only by
  managers and by the module's server-side code.
- **RV21. Alerts (our design).** A source alerts the managers when it is stale or
  missing and its last download attempt failed. The module then schedules **one**
  activity on the source, with the trusted authority's name, the source URLs and the
  last error. The activity goes to the e-CF manager user that R70a uses for review
  activities, taken from the first company with e-CF enabled. While that activity is
  open, no other activity is created for the source. The next successful download marks
  it done. Every failed download is also logged at warning level.

### F. Safety and tests

- **RV22. Where URLs come from.** The module downloads only from the URLs of sources. An
  automatic source is created only from a certificate whose signature chain to a trusted
  authority has already verified, so its URLs were set by an accredited CA. A
  certificate that fails R70a's path check never creates a source.
- **RV23. What goes into a request.** The request carries no data from the response, the
  buyer or the company, apart from what the URL itself contains. The User-Agent is a
  generic product string with no company data (our design).
- **RV24. Database-wide data.** Sources and cached CRLs are database-wide, like the
  trusted-authority list. They are not per company (our design).
- **RV25. No live CAs in tests.** No test downloads from a real certification authority.
  Tests use a test CA that is generated at test time, and a fake HTTP server or patched
  transport that serves its CRLs (`standards/testing.md`).
- **RV26. Library.** Parsing CRLs, verifying their signatures and reading the
  distribution points use the `cryptography` package, which Odoo Community 19.0 already
  depends on. The test CA uses that package's certificate and CRL builders. No new
  dependency is added.
- **RV27. Upgrade.** When the module is upgraded on a database that already has trusted
  authorities, the upgrade creates their automatic sources (RV5.1) and requests their
  download. Responses received before the upgrade are not re-checked.

## Data

All names are ours. The implementation may choose other technical names.

**New models**

- _Revocation source_ (`l10n_do_ecf.revocation.source`):
  - links: trusted authority (many2one to R70a's trusted-authority model);
  - issuing CA: its certificate (DER), subject (text) and SHA-256 fingerprint;
  - URLs: the ordered URL list (text, one per line) and the ignored URLs (text);
  - flags: origin (`automatic` / `manual`), active, refresh requested;
  - cached CRL: attachment (`ir.attachment`, `res_model` = this model, not public), its
    sha256 and size, the URL used, downloaded at, `this_update`, `next_update`, the CRL
    number (char, because a CRL number may have up to 20 octets) and the entry count;
  - attempts: last attempt at, last error kind, last error text (per URL), consecutive
    failures;
  - computed: state (RV12).

  Constraint: one active source per (issuing CA fingerprint, first URL).

- _Revoked entry_ (`l10n_do_ecf.revocation.entry`): source, serial number (lowercase hex
  without leading zeros, indexed), revocation date, reason code (RFC 5280 §5.3.1
  `CRLReason`, or empty). All rows of a source are replaced on each successful download.
  The largest list measured has 1,843 rows.

**Extended models**

- R70a's _buyer response under review_ (`l10n_do_ecf.response`) gains:
  - the received-at time, if it is not stored already;
  - the path certificates (DER of the signer and the intermediates, in order), so that
    RV17 can re-check them;
  - revocation results: a one2many of lines with certificate subject, serial (hex),
    issuer subject, result (`revoked` / `stale` / `missing` / `no_source`), source,
    revocation date, revocation reason, cached `nextUpdate` and last error;
  - an "accepted automatically" flag with its time (RV17).
- R70a's _trusted authority_ gains: a one2many to its revocation sources. It also needs
  its known intermediate CA certificates, if R70a's implementation does not already
  store them.

**Scheduled action**: "Refresh e-CF revocation lists", hourly, active (RV8).

## Acceptance tests

**Shared setup.** The test-time script builds a test CA with the `cryptography` package.
All its values are fictional, and its hosts use the reserved `.test` top-level domain
(RFC 6761).

- _Root_ "Test Root CA": RSA 2048, self-signed, valid 2026-01-01 to 2036-01-01, no
  distribution point. It is added to the trusted-authority list.
- _Issuing CA_ "Test Issuing CA": signed by Root, `cA` true, `pathLen` 0, key usage
  `keyCertSign` + `cRLSign`. Its distribution point is `http://crl1.ca.test/root.crl`,
  `http://crl2.ca.test/root.crl`. It is stored as the authority's intermediate.
- _Signer L_: signed by the Issuing CA, serial `0x1001`, subject `serialNumber`
  `131000002` (the buyer RNC of the existing tests). Its distribution point is
  `http://crl1.ca.test/issuing.crl`, `http://crl2.ca.test/issuing.crl`.
- _Signer M_: like L, serial `0x1002`.
- _Root CRL_: signed by Root, `thisUpdate` 2026-12-01 00:00, `nextUpdate` 2027-06-01,
  CRL number 1, no entries.
- _Issuing CRL_: signed by the Issuing CA. Unless a test says otherwise, `thisUpdate`
  2026-12-01 03:00, `nextUpdate` 2026-12-02 03:00 (a 1-day window, as Novosit's), CRL
  number 10, one entry: serial `0x1002`, revoked 2026-11-03 10:00, reason
  `keyCompromise`.

A fake HTTP transport serves these files at their URLs. The clock is fixed at
**2026-12-01 12:00 UTC** unless a test says otherwise. The e-CF is E310000000001, from
company RNC 131000001 to buyer RNC 131000002, accepted by DGII. All tests run without
network access (RV25).

1. **TV1 (RV5, RV8, RV9, RV11, RV12, RV19). First download.** Add Root with the Issuing
   CA as its intermediate. An automatic source for `root.crl` now exists, with issuer
   Root. A manager adds a manual source for "Test Issuing CA" with URLs
   `http://crl1.ca.test/issuing.crl` and `http://crl2.ca.test/issuing.crl`. Run the
   scheduled action. Both sources have `crl1` first, state `current`, the right
   `thisUpdate` and `nextUpdate`, entry counts 0 and 1, and a stored sha256. The issuing
   source has one revoked entry, `1002`.
2. **TV2 (RV1, RV13, RV14). Not revoked.** After TV1, POST an ACECF for the e-CF, signed
   with L's key and certificate, `Estado` 1. The answer is HTTP 200, and the move's
   approval state becomes `accepted`. No review record and no activity are created.
3. **TV3 (RV1, RV4, RV14, RV16). Revoked signer.** After TV1, POST the same ACECF signed
   with M. The answer is HTTP 200, and the move's approval state is unchanged. A review
   record in `pending_review` has one result line: subject with serialNumber 131000002,
   serial `1002`, issuer "Test Issuing CA", result `revoked`, revocation date 2026-11-03
   10:00, reason `keyCompromise`. The move's activity says the signer's certificate was
   revoked. Repeat with the entry's reason set to `certificateHold`: the result is the
   same.
4. **TV4 (RV12, RV13, RV14). Stale CRL.** Fix the clock at 2026-12-02 04:00, after the
   Issuing CRL's `nextUpdate`. The transport still serves the same file. POST an ACECF
   signed with L. The response goes to `pending_review`, with result `stale` and cached
   `nextUpdate` 2026-12-02 03:00. The issuing source is flagged for refresh, and the
   approval state is unchanged.
5. **TV5 (RV9, RV11, RV13, RV21). CRL unreachable.** Start with no cached CRLs. The
   transport refuses connections to `crl1.ca.test` and `crl2.ca.test`. Set up the two
   sources as in TV1 and run the action. Both sources are `missing`, with last error
   "connection error" for both URLs and one consecutive failure. One activity exists on
   each source. Run the action again: there are two consecutive failures and still one
   activity per source. POST an ACECF signed with L. It goes to `pending_review`, with
   result `missing` for L and for the Issuing CA certificate, and the last error shown.
6. **TV6 (RV17, RV21). Re-check after recovery.** Continue TV5: make the transport serve
   the files, and run the action. Both sources become `current` and their activities are
   marked done. The review from TV5 is now
   `accepted automatically after the revocation check`, and the move's approval state is
   `accepted`. Run TV5 and TV6 again with M as the signer: after recovery, the review
   stays `pending_review` and its result changes to `revoked`.
7. **TV7 (RV2, RV13). Revoked intermediate.** Serve a Root CRL (CRL number 2) that lists
   the Issuing CA certificate's serial. Run "Download now" on the root source. POST an
   ACECF signed with L. It goes to `pending_review`, with result `revoked` on the
   Issuing CA certificate. L itself is `clear`.
8. **TV8 (RV8). Due rules.** Set the clock to 2026-12-01 12:00.
   - (a) A source last downloaded at 2026-11-30 11:00, with `nextUpdate` 2026-12-04, is
     downloaded (more than 24 h since the last success).
   - (b) A source last downloaded at 2026-12-01 10:00, with `nextUpdate` 2026-12-01
     20:00, is skipped.
   - (c) A source last downloaded at 2026-12-01 10:00, with `nextUpdate` 2026-12-01
     13:30, is downloaded (less than 2 h left).
   - (d) A source last downloaded at 2026-12-01 10:00, with `nextUpdate` 2026-12-01
     11:00, is downloaded (already expired).
   - (e) A source last downloaded at 2026-12-01 11:30 that has the refresh flag set is
     downloaded.
9. **TV9 (RV9). Mirror failover and redirect.**
   - (a) `crl1` answers HTTP 404 and `crl2` serves the CRL. The source is `current`, the
     URL used is `crl2`, and the download counts as a success.
   - (b) `crl1` answers 301 to `http://mirror.other.test/issuing.crl`, which serves the
     CRL. The download succeeds through the redirect.
   - (c) A chain of 4 redirects fails, and so does a redirect to `ftp://`.
10. **TV10 (RV10). Rejected downloads keep the old cache.** After TV1, serve in turn
    each of the following as the Issuing CRL:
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

11. **TV11 (RV5, RV13). Discovering a new distribution point.** Create Signer N, issued
    by the Issuing CA, whose distribution point is `http://crl3.ca.test/issuing-b.crl`,
    which no source has. POST an ACECF signed with N. It goes to `pending_review` with
    result `missing`. A new automatic source for `crl3` exists, with the refresh flag
    set, and the scheduled action has been woken. Run the action, with `crl3` serving a
    CRL that does not list N. The review is accepted automatically (RV17).
12. **TV12 (RV5, RV7, RV13). No distribution point.** Start as TV1, but without the
    manual source for "Test Issuing CA". Create Signer P, issued by the Issuing CA, with
    no distribution point extension. POST an ACECF signed with P. It goes to
    `pending_review` with result `no_source`, and no source is created. A manager adds a
    manual source for "Test Issuing CA" with URL `http://crl1.ca.test/issuing.crl`, and
    runs "Download now". A new ACECF signed with P is accepted.
13. **TV13 (RV3). Fingerprint branch.** Add M's fingerprint to the buyer's
    trusted-certificate list. With TV1's cache, an ACECF signed with M goes to
    `pending_review` with result `revoked`. With the cache stale (clock 2026-12-02
    04:00), an ACECF signed with L, whose fingerprint has also been added, is accepted.
    A self-signed pinned certificate is accepted with no revocation lookup.
14. **TV14 (RV1). ARECF.** After TV1, deliver the e-CF to the fake buyer. The buyer
    returns an ARECF with `Estado` 0, signed with M. The delivery state becomes
    `received_unverified`, and a review record has result `revoked`. Signed with L, the
    delivery state becomes `received`.
15. **TV15 (RV15). No download in the request path.** With the cache stale, patch the
    transport to fail the test if it is called during the ACECF request. POST an ACECF
    signed with L. The transport is not called. The response is `pending_review` with
    result `stale`.
16. **TV16 (RV20). Access.** An invoicing user cannot create, edit, archive or download
    a source (AccessError), and cannot read a source's CRL attachment. The same user can
    read the result lines of a review record of their company.
17. **TV17 (RV17). Re-check limits.** A review recorded 31 days before a successful
    refresh is not re-evaluated. A review for an e-CF whose approval state a user
    changed after the review was created is not applied automatically. It stays pending,
    and its results are refreshed.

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

Each one states the default this spec takes until the maintainer decides.

- **QV1. The CA-chain branch may never match the certificates sold for e-CF.**
  Viafirma's policy for its tax-process certificate puts the holder's **cédula**,
  formatted as `IDCDO-<number>` (or `PAS…` for a passport), in the subject
  `serialNumber`. OGTIC's policy for natural persons does the same. Cámara de Comercio's
  page for its e-invoicing certificate lists only the person's name, identity document,
  email and country among the certificate's properties. None of these sources says that
  the company's RNC goes into `serialNumber`. Under R70a, which compares `serialNumber`
  with `RNCComprador`, the CA-chain branch would then never trust such certificates, and
  this spec would mostly come into play through RV3. (Real end-entity certificates were
  not examined, so this comes from the policies, not from measurement.) Default: this
  spec does not change R70a. The maintainer may want R70a to also accept the RNC in
  `organizationIdentifier` (`VATDO-<RNC>`, as the CA certificates of Novosit, ABA and
  Cámara de Comercio carry it), or to map a holder's cédula to the buyer. Either change
  belongs in a separate issue against R70a.
- **QV2. Hourly job instead of strictly daily.** The maintainer asked for a daily job.
  Three authorities issue CRLs valid for only 24 hours, so a once-a-day download would
  leave their lists stale for up to about 23 hours a day. Default: an hourly job
  downloads each list at least daily and again near and after its `nextUpdate` (RV8).
  Alternative: daily only, accepting that most responses signed under those three
  authorities will wait for review.
- **QV3. Automatic acceptance after a re-check.** RV17 applies a held response on its
  own, once a fresh CRL shows its signer was not revoked. This keeps short outages and
  the daily CRL changeover from creating manual work. Default: on. Alternative: never
  apply automatically, and only update the review's reasons.
- **QV4. Pinned certificates and stale lists.** RV3 lets a pinned fingerprint through
  when the CRL is stale or missing, and blocks it only on a positive `revoked`. Default:
  as written. Alternative: treat pinned CA-issued certificates exactly like the CA-chain
  branch.
- **QV5. SHA-1 signed CRLs.** Avansi's legacy issuing CA ("AVANSI CERTIFICADOS
  DIGITALES") and root sign their CRLs with SHA-1 RSA. The intermediate certificate is
  itself SHA-1 signed. Default: CRLs accept the same algorithms R70a accepts for
  certificate signatures (RV10.3). If R70a rejects SHA-1, that hierarchy cannot be
  trusted at all. It has no revoked entries and is probably no longer issuing. Its
  successor ("VIAFIRMA QUALIFIED CERTIFICATES", 2023) uses SHA-256.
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
root trusts every CA under it, including non-Dominican ones. An administrator who wants
only Novosit and ABA would need to trust the two intermediates instead, if R70a allows
an intermediate as trust anchor.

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
