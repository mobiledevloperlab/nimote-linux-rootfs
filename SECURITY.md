# Security policy

Report suspected vulnerabilities in the RootFS release pipeline privately to the
repository owner. Do not open a public issue containing a private key, a seed, a
release credential, an unpublished manifest or a device credential.

## In scope

- signing-key exposure or a key that does not match the committed public key;
- a manifest or archive that a client would accept but that does not match the
  signed size/SHA-256;
- workflow injection, unsafe shell interpolation or secret leakage in logs;
- release/tag immutability bypass;
- a supply-chain pin that moves without a reviewed config change.

## Out of scope

- vulnerabilities in upstream distribution packages (report them upstream and
  to the distribution security team);
- the Android client's unrelated code (use the NimoteCode security process);
- a deliberately local QA build signed with the QA key but not published.

## Response

The owner will withdraw affected releases through the documented workflow,
rotate keys if necessary, publish a new version with a newer `issuedAt`, and
coordinate a client update. Historical artifacts remain available for audit
unless a key compromise requires a documented exception.
