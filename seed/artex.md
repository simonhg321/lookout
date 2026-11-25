**Source:** FBI FLASH-20261113-001, "Threat Overview of ARTEX Autonomous Penetration Testing Framework", 13 November 2026, TLP:CLEAR. FBI only, no co-signers. 13 pages.

## The short version

ARTEX is an open-source AI agent framework built for penetration testing. Attackers now use it to run whole intrusions, from first scan to data theft, with very little human effort. The FBI says some intrusions went from first targeting to privileged access **in under three hours**.

## What ARTEX is

- **Build:** a multi-agent platform written in Go. The operator states a goal in plain language and the agents turn it into commands.
- **Models:** it has none of its own. It plugs into outside models: Claude, GPT, DeepSeek, GLM, Grok, Kimi. On attacker-run instances the Chinese models dominate, mostly DeepSeek Flash, for cost and "lack of observable guardrails when framed for penetration testing."
- **Origin:** released on GitHub in July 2026 by a developer called "Autumn-27". The developer pulled the repository on October 8 after abuse reports.
- **Spread:** forks, mirrors and a paid version (ARTEX PRO) keep it available. Researchers counted over 1,600 exposed ARTEX consoles in early November.

## What it has been used for

- **South Korean financial institutions:** personal data on about 67,000 people taken.
- **ConnectWise Cloud Backup:** a supply chain compromise that led to attempted sign-ins to more than 2,250 downstream customer tenants.
- **Storm-3358:** a financially motivated campaign against the financial sector, with servers still active on November 6.
- **Sectors hit:** financial services, government, technology, defense, semiconductors, energy, healthcare, manufacturing, telecom, legal.

## How it gets in and what it does

- **No new exploits.** The FLASH names no CVEs. Entry is through ordinary web flaws: SQL injection, SSRF, XXE, anonymous file upload, unsigned SAML assertions, missing API authentication, admin passwords hardcoded in JavaScript. Also stolen VPN configurations and trust relationships with partners.
- **It goes for the neglected edge:** partner and supplier portals, legacy services, mobile backends, employee apps, one-off business-unit apps.
- **Cloud credentials are tested in seconds.** For any credential it finds (Azure SAS tokens, storage account keys, service principals, AWS IAM users) it checks what the credential can do with dry runs and test blob writes and deletes.
- **Inside the network:** standard Active Directory attacks (Kerberoasting, DCSync, reading LAPS passwords), and it inventories which Windows machines lack endpoint protection. In the cited case, lateral movement to domain controllers was blocked by endpoint protection.
- **Tooling:** web shells, open-source remote access tools (WISP, vshell, AdaptixC2), Chisel and SoftEther tunnels, Tor and residential proxies.

## Why this matters for a financial institution

- **Finance is named first** in the sector list, and two of the three named campaigns hit financial institutions.
- **Speed is the change, not technique.** Every technique listed is one a competent team already defends against. What is new is that all of them are tried at once, against everything exposed, by an operator who may have little skill.
- **The weak points are the forgotten ones.** The systems it favors are the ones that get the least security attention.
- **Third parties are a way in.** The headline supply chain case is a backup vendor.
- **It is noisy.** Bursts of failed attempts, sequential lookups, and sub-agents repeating each other's requests. That is a detection opportunity if alerts are acted on quickly.

## What the FBI recommends

1. Inventory everything internet-facing, including peripheral systems.
2. Restrict cloud administration, publishing endpoints, hypervisors and **backup platforms** to trusted networks.
3. Apply least privilege to application permissions and consent grants. Monitor for credentials being added to applications.
4. Rate-limit and alert on high-impact business APIs. On partner and employee portals, alert on sequential lookups and unusually high record counts per session.
5. Do not return stack traces, SQL errors or internal paths to unauthenticated users.
6. Scan repositories, pipelines and images for exposed secrets, and rotate what is found.
7. ConnectWise customers: review every Microsoft 365 tenant where the application was ever installed, back to at least October 1, 2026.

## Indicators

24 IP addresses and one domain (`xcai[.]pro`, an LLM API reseller). No file hashes. Behavioral signs: unexpected outbound calls from servers to `api.anthropic.com`, `api.deepseek.com`, `open.bigmodel.cn` or `api.x.ai`; sequential enumeration of login and search endpoints; `.aspx` or `.jsp` files in unexpected web paths. The full list is in the PDF, pages 6 to 8.

## Limits of this write-up

- The FLASH is a roll-up of 11 vendor reports (Microsoft, CrowdStrike, Google and Mandiant, Check Point, Censys, Akamai, Zscaler, CERT-EU). It adds no original FBI findings that I can see. **I have read only the FLASH, not the source reports.**
- BLOODALCHEMY malware is mentioned twice with no explanation.
- One ATT&CK ID in the table has a typo (`T11558.003`).

## Next reading

- Microsoft, "AI-driven, large-scale nation-state campaign using ARTEX enables supply chain compromise," October 21, 2026
- Google Threat Intelligence Group and Mandiant, "ARTEX and Friends: Enter Agentic Offensive Frameworks – Defensive Strategies from Mandiant Consulting," October 30, 2026
- Microsoft, "ARTEX abuse expands as cybercriminals target financial sector," November 2026
