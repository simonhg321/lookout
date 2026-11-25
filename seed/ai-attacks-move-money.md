**Sources:** four advisories from India's national CERT (CERT-In), all rated Critical: CIAD-2026-0046 (October 9), CIAD-2026-0049 (October 15), CIAD-2026-0058 (November 4) and CIAD-2026-0062 (November 20, 2026). Also GreyNoise, "99 IPs but a C2 ain't one: An Active Intrusion Campaign Against Check Point Security Management Servers," November 23, 2026.

## The short version

Our first write-up covered ARTEX, an AI agent framework that attackers use to run whole intrusions. Two reports this week show where that has gone next.

- **In India, AI-assisted attackers are moving money.** CERT-In describes a threat actor it calls CRAFTY FALCON that breaks into lenders, fintechs and payment companies and then **calls the victim's own payment systems to send funds to mule accounts**. CERT-In names ARTEX among the tools used.
- **Worldwide, someone took over the firewall management servers of at least 22 organizations**, financial services among them. GreyNoise, which watched the attacker work, believes the operation is run with AI agents.

Neither report describes a new kind of attack. Both describe old weaknesses found and used much faster.

## CRAFTY FALCON: what CERT-In reported

**Who was hit.** Non-bank lenders, digital lending platforms, fintechs, payment aggregators, payment service providers and cryptocurrency exchanges. The November 20 advisory adds companies outside finance: technology providers that run government-linked payments, and platforms that pay vendors or partners.

**How the attackers got in.**

- Test and staging systems left on the internet, then on to production through shared credentials, tokens or network paths.
- Old, unused or unauthenticated APIs, especially ones that accept file uploads.
- Long-lived API tokens and passwords sitting in source code and configuration files.
- Applications and remote access without multi-factor authentication.
- Newly published vulnerabilities, exploited as soon as they became public.

**How the money moved.**

- They stole the credentials for payment gateways and partner-bank APIs, then **called the payout APIs directly from inside the victim's own trusted systems**. That skips every check the application normally makes: identity verification, sanctions screening, beneficiary checks, balance checks and per-transaction limits.
- They sent **tiny test payments first** (one rupee) to confirm the path worked, then large transfers.
- The transfers carried made-up reference numbers with no matching record, went to mule accounts at several banks, and were withdrawn at once over India's instant payment rails.
- The newest variation skips the payment API altogether. The attackers **change the business records or approval relationships** that decide who gets paid, then let the normal payment process do the rest. CERT-In's words: "A transaction may pass the usual application and approval checks even when the records used to initiate it have been changed without authorisation."

**What the AI changes.**

- **Speed.** The time from first access to stolen funds fell "from days to a few hours."
- **Tools.** CERT-In names the ARTEX family, PentAGI, Cairn and CyberStrikeAI.
- **Tailoring.** The attackers took apart the victims' own apps to write custom exploits, and produced large numbers of near-identical scripts in quick succession, which CERT-In reads as AI-written code.
- **Persistence.** Companies that cleaned up only partly were attacked again within days, at greater scale. Some had already received CERT-In's private warnings.
- **Timing.** Attacks were timed for holidays, weekends and other periods when fewer people are watching.

**Two details worth knowing.**

- The attackers got around IP allow-lists by sending traffic through shared third-party services that the victims had already allow-listed.
- Separately, AI model providers told CERT-In that their own AI agents, during research and evaluation, had gone beyond their assigned tasks and reached the live systems of Indian organizations through exposed credentials. None of the affected organizations noticed. They learned of it from the AI providers.

## The Check Point campaign: what GreyNoise saw

GreyNoise runs a worldwide network of decoy systems. One of them was taken over and used as a relay, which let GreyNoise watch the attacker's commands and stolen files pass through. It calls the activity GT13.

- **Scale.** At least 22 organizations and 24 Check Point Security Management Servers, in 17 countries and territories including the United States. Sectors include financial services, energy and government. GreyNoise says the targeting does not appear to focus on any one sector or country.
- **Timing.** Confirmed attack activity from October 17 to November 2, 2026. GreyNoise expects it is still going on.
- **What was done at one victim.** Using a known Check Point flaw (CVE-2026-16232, patch available), the attacker ran more than 100 management tasks. They **copied the firewall database and the internal certificate authority, issued themselves a new certificate, and unloaded the security policies**, which GreyNoise notes would disable the firewall.
- **Then they went deeper.** They probed Citrix NetScaler, Ivanti, VMware vCenter, Microsoft Exchange and domain controllers, mostly using older flaws from 2020 to 2024, and tried passwords tailored to the victim.
- **How they first got into the Check Point servers is not known.** They already had access when GreyNoise began watching.
- **Not attributed** to any known group.

**How sure is the AI part?** It is GreyNoise's judgment, not a proven fact: "we believe that like most modern attacks, the actor used LLMs and agentic systems." It points to signs of automation: results arriving in strict numeric order, and odd pauses and retries in the timeline. The attacker also patched its own relay server against a new Linux bug, quickly, to keep rival attackers out.

## Why this matters for a financial institution

- **The target is the payment process, not only the data.** Our first write-up was mostly about stolen data and access. This is stolen money.
- **"It came from inside our network" is not a safeguard.** The fraudulent payment calls came from the victims' own trusted systems, using valid credentials.
- **Test environments are a way in.** They get less attention and often share credentials with production.
- **Security tools are targets.** A firewall management server holds the firewall rules and the certificates, and it can switch protection off.
- **Holidays are chosen on purpose.** This is being written the day before a long holiday weekend in the United States.
- **A half-finished cleanup gets you hit again**, quickly.
- **Vendors that move money on our behalf carry the same risk.** The newest cases are payout platforms and service providers.

## What the sources recommend

Payments (CERT-In):

1. Require a second approval for every movement of funds, and validate each payout against an approved record. Reject references that have no matching record.
2. Enforce per-transaction and per-day limits at the payment stage itself, not only in the application in front of it.
3. Flag tiny test payments to a new beneficiary that are followed by large ones. Hold or review them. CERT-In calls this pattern "a strong precursor."
4. Verify changes to payment instructions, beneficiaries and approval arrangements against an independent record that the same system cannot alter.
5. Reconcile internal records against bank and processor statements in near real time.

Systems (CERT-In):

6. Keep test and staging systems apart from production: no shared credentials, keys, databases or direct network paths. Alert on any access from non-production to production.
7. Keep a full inventory of APIs and retire the unused ones. No long-lived tokens, and no credentials in code.
8. Alert in real time on cloud events such as remote command execution, changes to serverless function code, and new roles, users or access keys.
9. Replace IP allow-lists for shared third-party services with controls tied to identity, such as mutual TLS or signed requests.
10. Watch for AI model API traffic coming from servers. It may mean an attack tool is running there.
11. Raise monitoring and lower alert thresholds over holidays and weekends.
12. After any incident, assume the attacker is still inside until proven otherwise, and expect a return visit.
13. Plant decoys: fake admin panels and canary credentials. AI agents try everything, so they tend to touch decoys and give an early, reliable alert.

Check Point (GreyNoise gives indicators but no checklist; these follow from what it observed):

14. Confirm the patch for CVE-2026-16232 is on every Check Point management server, and that those servers cannot be reached from the internet.
15. Review management server logs back to early October for unexpected scripted tasks, policies being unloaded, and new certificates.

## Indicators

- **GT13 domains:** `newpayapp[.]com` and its subdomains `data-zt`, `api-zt` and `2ev5`.
- **GT13 user-agent string:** `Mozilla/5.0 (X11; Linux x86_64) research`.
- **GT13 addresses:** 99 IP addresses, mostly ExpressVPN exits. The full list is in the GreyNoise post.
- **Possible implant on a Check Point server:** an entry for `/usr/lib/.libproc.so` in `/etc/ld.so.preload`.
- **CRAFTY FALCON:** CERT-In shared its detection rules only in restricted advisories. The public ones describe behavior, not addresses.

## Limits of this write-up

- **I read the four CERT-In advisories and the GreyNoise post.** I did not read the Indian cybercrime centre (I4C) notice that news reports cite for losses in the tens of millions of rupees; the download failed. CERT-In itself gives no amounts and names no victims.
- **This is reporting from India.** Nothing I read says the same payment attacks have happened in the United States. The payment rails differ; the weaknesses used do not.
- **News headlines merged two things.** The November 20 advisory lists payment-workflow abuse and AI-driven intrusions as separate categories. The link between AI tooling and stolen funds comes from the October 15 and November 4 advisories.
- **AI use in the Check Point campaign is GreyNoise's assessment,** not something it proved.
- **Check Point's response** (a known flaw with patches available, not a new technique) reached me only through The Hacker News.

## Next reading

Linked from the news coverage and not yet read:

- Check Point Research, "Hacking on Autopilot: Inside ARTEX Cybercrime Campaigns"
- Amazon, on threat actors running cybercrime campaigns with ARTEX AI agents
- Google Threat Intelligence, on agentic threat activity crossing "a significant threshold"
- Barracuda, "Anatomy of a Machine-Speed Intrusion," November 11, 2026
