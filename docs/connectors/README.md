# Connector setup

Every connector is set up the same way:

1. In Vouchstone LegalCRM go to **Connectors**, pick the system and choose **Set up**. This creates a Connector Account.
2. The account page shows the **OAuth redirect URI** and **Webhook URL**. Paste them into the vendor's developer console.
3. Enter the credentials, then **Save**. OAuth connectors: **Connect**, approve in the vendor's window, and you come back connected. Key connectors: **Test**.
4. After connecting, Vouchstone LegalCRM registers webhooks where the vendor allows it through the API, and starts the first backfill.
5. In **Vouchstone LegalCRM Settings**, choose the default practice-management, e-signature, document and court-data accounts.

The `verification` label says how each connector was built:

- **docs**: endpoints and webhook formats follow the vendor's public API documentation.
- **partner**: API access comes through the vendor's partner or customer program. Endpoints follow their reference; firm-specific values sit in `extra_config` so onboarding needs no code change. Run **Test** and a sandbox sync before going live.

## Tier rules

- **Tier 1**: the connector holds records the CRM tracks (matters, contacts, signatures, documents, dockets), and the vendor offers an API a firm can enable. Two-way or event-driven sync.
- **Tier 2**: relevant to a matter, but the API is enterprise-only or not record-oriented. Link from the matter page with a configurable tenant URL.
- **Tier 3**: legal AI and research tools that work on a matter. Deep link from the matter page.

## Practice management

### Clio (docs)
- **Auth:** OAuth 2.0. Create an app in the Clio developer portal and set the redirect URI. Scopes: matters, contacts, webhooks (plus documents if you plan to extend it).
- **Region:** US, CA, EU or AU host, set by the account's Region field.
- **Syncs:** contacts, then matters (client, status, dates, practice area, responsible attorney), with `updated_since` cursors. Vouchstone LegalCRM-created matters are pushed with their client contact.
- **Webhooks:** registered automatically for matter and contact events. The handshake secret (`X-Hook-Secret`) is captured per webhook, and deliveries are verified with `X-Hook-Signature`. Clio webhooks expire after at most 31 days; a daily job renews them.

### 8am MyCase (partner)
- **Auth:** OAuth 2.0 through the MyCase Open API partner program.
- **extra_config:** `oauth_authorize_url`, `oauth_token_url` and `api_base` from your partner onboarding (defaults are placeholders); `firm_subdomain` for deep links.
- **Syncs:** clients and cases, both ways. Set the webhook signing secret if MyCase gives you one.

### Filevine (partner)
- **Auth:** personal access token plus client ID and secret. Vouchstone LegalCRM exchanges the PAT at `identity.filevine.com` and discovers your org and user IDs.
- **extra_config:** `project_type_id` (required to create projects); `identity_url` if you use a non-US tenant.
- **Syncs:** contacts and projects. Webhook subscriptions are created in Filevine pointing at the account's webhook URL.

### LawVu (partner)
- **Auth:** API key. **extra_config:** `api_base` for your tenant.
- **Syncs:** matters, both ways.

## Contracts and e-signature

Engagement letters carry anchors for every provider: `/sig1/` and `/date1/` (Docusign anchor tabs) and `{{Signature;role=Client;type=signature}}` (DocuSeal text tags). Keep them in custom templates.

### Docusign (docs)
- **Auth:** OAuth 2.0 authorization code, scopes `signature extended`. Use Environment = sandbox for a developer account (`account-d.docusign.com`).
- After connecting, the account ID and `base_uri` are discovered automatically.
- Each envelope carries its own `eventNotification`, so no account-wide Connect setup is needed. For HMAC verification, add an HMAC key in Docusign Connect settings and paste it as the webhook secret.

### DocuSeal (docs)
- **Auth:** API key (`X-Auth-Token`). Set **Base URL override** for self-hosted DocuSeal.
- **Webhooks:** in DocuSeal settings, add the webhook URL with a custom header `X-Vouchstone-LegalCRM-Secret: <your webhook secret>`.
- **extra_config:** `signer_role` (default `Client`, which must match the role in the text tag).

### SignNow (partner)
- **Auth:** OAuth 2.0 (Basic client credentials at the token endpoint). Sandbox uses the eval hosts.
- Documents are uploaded, a free-form invite is sent, and a `document.complete` callback is registered per document. **extra_config:** `sender_email`.

### Ironclad (partner)
- **Auth:** API token; API access is enabled by Ironclad.
- **extra_config:** `template_id` (required), `attribute_map` (Ironclad attribute ID → `signer_name` / `signer_email` / `subject` / `reference`), optional `public_key` (PEM) to verify webhook signatures.
- The executed contract stays in Ironclad's repository and Vouchstone LegalCRM links to it.

### Juro (partner)
- **Auth:** API key (`x-api-key`). **extra_config:** `template_id` (required), `field_map` (Juro smart-field title → request key).

## Documents

### Box (docs)
- **Auth:** OAuth 2.0 custom app. **extra_config:** `root_folder_id` (default `0`, all files), `primary_signature_key` and `secondary_signature_key` from the app's Webhooks tab.
- A folder is created per matter from **Vouchstone LegalCRM Settings → Folder template** (`Clients/{client}/{matter_number} {matter}`), and a folder webhook keeps the document list current. Client portal uploads land in that folder.

### Dropbox (docs)
- **Auth:** OAuth 2.0 with offline access. Use the app key and secret as Client ID and secret.
- **Webhooks:** set the webhook URL in the Dropbox App Console. Vouchstone LegalCRM answers the `challenge` and verifies `X-Dropbox-Signature` with the app secret.

## Court data

### CourtListener (docs)
- **Auth:** API token from your CourtListener profile.
- **Watching a docket:** Matter → Court dockets → Watch a docket (docket number plus CourtListener court ID, e.g. `nysd`). Vouchstone LegalCRM subscribes a docket alert and backfills entries.
- **Webhooks:** in CourtListener's webhook settings, add the account's webhook URL for docket alerts. New filings become Docket Entries plus a "Review new filing" deadline for the responsible attorney.
- The docket-entries endpoint needs extra permission on some accounts. Without it, Vouchstone LegalCRM falls back to the docket's last filing date.
- **Conflict checks:** turn on **Vouchstone LegalCRM Settings → Also search CourtListener party names** to add litigation history as informational hits.
- Optional: **Webhook IP allowlist** in Vouchstone LegalCRM Settings.

## Tier 2 and 3 (links)

Set up an account only if you want a firm-specific URL. Put it in `extra_config` as `url_template`, for example:

```json
{"url_template": "https://acme.relativity.one/Relativity/"}
```

Templates may use `{matter}`, `{matter_number}`, `{client}` and `{query}`. Links with no default URL (BoardWise, General Legal, Lawve AI, Legal Brain Agent, Legal Data Hunter, Lloyd, SuperLawyer, TopCounsel) appear only after you set one.

## Writing a new connector

See `.claude/commands/add-connector.md` and `vouchstone_legalcrm/core/connectors/base.py`.
