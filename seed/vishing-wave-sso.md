**Sources:** Palo Alto Networks Unit 42, "Dialing for Data: Inside the Com's High-Profile Heists," November 20, 2026. Also BleepingComputer, "New Inception extortion gang launches large-scale vishing campaign," November 24, 2026, and The Hacker News, "Okta Links ShinyHunters-Associated Vishing Group to New INCEPTION Data Leak Site," November 24, 2026.

## The short version

Several criminal crews are phoning employees, pretending to be the IT help desk, and walking them through a fake sign-in page. The page passes the password and the multi-factor approval to the attacker as the employee types. **Within minutes the attacker adds their own phone as an approved device**, copies data out of Microsoft 365, and demands payment not to publish it.

Financial services was the most targeted industry in August. Nothing in this is AI-driven. It belongs here because it is working right now against companies like ours, and because ordinary multi-factor authentication does not stop it.

## Who is doing it

- **"The Com"** is the name researchers use for a loose community of criminal crews. Unit 42 tracks seven related groups in it, including ShinyHunters. Two of the seven are new since September.
- **Inception** appeared on November 17 with a leak site naming seven large companies. None has confirmed a breach. Okta assesses that Inception is "very likely" an existing ShinyHunters-linked crew under a new name, after arrests disrupted the old one. Inception denies the link.
- **The crews share tools.** Unit 42 names a shared phishing kit called Doko's Panel.

## Who is being hit

- **Industries.** Financial services, healthcare and legal services first. Unit 42 says these attackers went after financial services about twice as often as healthcare in August. Healthcare overtook it in September, and both led in October.
- **Countries.** Mostly the United States, then Australia and the United Kingdom.
- **The common profile.** Organizations with large volumes of sensitive data, a spread-out workforce, single sign-on, and heavy use of cloud collaboration tools.
- **The people.** Not generic mailboxes. The callers look for the people and systems that hold high-value files: investment records, deal pipelines, customer databases.
- **They come back.** Unit 42 saw the same organization targeted again weeks after a failed attempt.

## How the attack works

1. **The call.** Someone claiming to be internal IT phones an employee about a sign-in problem. Calls reach both work computers and personal phones.
2. **The page.** The employee is sent to a sign-in page built for their company. Recent ones use legal-sounding names, such as `legal-<company>[.]com`. Earlier waves used help desk, support and claims themes.
3. **The relay.** The page sits between the employee and the real sign-in. It passes along the password and the MFA approval in real time, and the attacker keeps the signed-in session.
4. **Staying in.** Within minutes the attacker enrolls their own MFA device. One crew reused the same device name, "Pixel 10a," across victims. They also approve outside apps, create temporary cloud credentials, and change mailbox rules to hide alerts.
5. **Taking the data.** Scripts pull mail, OneDrive and SharePoint content through Microsoft's own interfaces.
6. **The demand.** Extortion messages arrive by email and Microsoft Teams, sent to employees from a compromised internal account, pointing to a negotiation site on Tor.

One crew also talks victims into installing a browser extension named "Google Chrome." It logs keystrokes, steals sign-in cookies, captures the screen and can turn on the webcam.

## Why ordinary MFA does not stop it

The employee really does sign in and really does approve the prompt. The fake page simply hands both to the attacker. Codes by text, authenticator codes and push approvals can all be relayed this way. Unit 42 recorded one full sequence at a financial services firm, from password entry to a number-matching prompt.

**Passkeys and hardware security keys are the exception.** They check which website is asking, so a look-alike page gets nothing. Okta says this phishing kit cannot get past passkeys or Okta FastPass.

## Why this matters for a financial institution

- **We fit the target profile** on every point Unit 42 lists.
- **The attack runs through the help desk relationship.** The caller poses as IT, and employees are used to doing what IT asks.
- **There is no ransomware to detect.** Nothing is encrypted. The first sign may be the extortion message itself.
- **Speed.** A new MFA device enrolled within minutes means the window to catch it is short.
- **The extortion is built for regulated firms.** Unit 42 describes threats to publish client agreements and to report the victim to regulators.

## What the sources recommend

1. **Move to phishing-resistant sign-in:** passkeys or FIDO2 security keys, starting with the people who hold the most sensitive data.
2. **Tighten help desk identity checks.**
3. **Get visibility into identity actions.** From what Unit 42 observed, the one to alert on is a new MFA device enrolled minutes after a sign-in.
4. **Allow only approved browser extensions.**
5. **Alert on unauthorized data exports** from mail, OneDrive and SharePoint.
6. **Review DNS, proxy and identity provider logs back to October 21, 2026** for the domain patterns below.

For everyone on the team: if someone phones claiming to be IT and sends you to a link to sign in, hang up and call the help desk on the number you already have.

## Indicators

- **Legal-themed look-alike domains:** `legal-<company>[.]com`, `legaldept-<company>[.]com`, `<company>[.]legal`, `<company>-legal[.]com`.
- **Earlier themes:** `<company>.claims`, `<company>.report`, `<company>-okta.com`, and names built from words like `sso`, `mfa`, `passkey`, `helpdesk`, `enroll` and `setup`. Examples: `mfaregister[.]com`, `oskeyregister[.]com`, `mfapasskeysetup[.]com`.
- **Redirect pages:** `connect-pages-<company>.pages.dev`.
- **Fake extension download site:** `oskeysetup[.]com`.
- **Script fingerprints in sign-in and Microsoft 365 logs:** user agents `python-httpx` and `python-requests/2.34.2`.
- **A new MFA device named "Pixel 10a."**

ReversingLabs has confirmed 21 phishing domains and 41 more believed to be part of the Inception setup. The lists are in the source reports.

## Limits of this write-up

- **I read the Unit 42 report and the two news articles.** I did not read the Okta or ReversingLabs reports themselves; what they say reached me through the news coverage.
- **Unit 42's industry figures come from counting look-alike domains,** which shows who was targeted, not who was breached.
- **The companies named on Inception's leak site have not confirmed anything.** A look-alike domain for a company is not proof it was attacked.
- **The Unit 42 report is also a product pitch.** I left out the product claims.

## Next reading

- Okta Threat Intelligence, on the cluster it calls O-UNC-053 and the Inception leak site
- ReversingLabs, on the Inception phishing infrastructure
- Push Security, "Inside a Criminal Phishing Panel"
