**Sources:** Microsoft Threat Intelligence, "What defenders need to know about ARTEX, the agentic AI framework threat actors abuse," November 25, 2026. Also The Record, "Microsoft: China's Salt Typhoon hackers are using Artex," November 25, 2026, and BleepingComputer, "Italy and Switzerland warn of autonomous AI-driven cyberattacks," November 25, 2026.

## The short version

Our first write-up covered what ARTEX is and what the FBI said about it. This one covers the other half: **how you would notice it, and what to fix first.**

- **Microsoft has published its defender guide.** It is long (a 30-minute read) and practical: what ARTEX does at each step, six ready-made hunting queries, and 19 recommendations.
- **The main message is that ARTEX is fast and loud, not clever.** In Microsoft's words, it "does not introduce new attack techniques." By default it makes no effort to hide. The best way to catch it is to watch for bursts of activity no person could produce.
- **More groups are using it.** Microsoft names six, including Salt Typhoon and Crystal Typhoon, which The Record describes as Chinese state-backed.
- **More governments are warning about it.** Italy and Switzerland issued alerts the same day.

## How fast it is

Three numbers from Microsoft, all from real intrusions:

- **Under three hours** from first targeting to privileged access, in several intrusions by the group Microsoft calls Storm-0940.
- **Five minutes** in one case, from an AI agent searching GitHub for leaked application secrets to taking data out of an Azure Key Vault.
- **More than 151,000 failed sign-ins**, peaking at 2,900 a minute, in one password-guessing campaign against Microsoft 365.

Microsoft also says that, depending on how it is set up and how well the target is defended, ARTEX can go from first scan to lasting privileged access "in a matter of minutes."

## Who is using it

Microsoft names six groups. It gives detail on only one.

- **Storm-0940.** Used ARTEX in the ConnectWise supply chain compromise. It sped up password guessing against Microsoft 365, then used stolen application credentials to reach downstream customers through a third-party app those customers had already approved. In that campaign the agents added their own credentials to applications, and one application gave itself the Global Administrator role.
- **Storm-3358.** Named in connection with Microsoft's earlier report on criminals targeting the financial sector. No new detail here.
- **Onyx Sleet and Pearl Sleet.** Named with no detail. Microsoft links them to its report on North Korean groups adopting AI.
- **Crystal Typhoon and Salt Typhoon.** Microsoft says both have "integrated ARTEX into their tooling." No detail on what they did with it.

The Record adds context that is not in Microsoft's post: Salt Typhoon is the group U.S. agencies blame for breaking into at least nine telecommunications companies in 2024.

## How it works, briefly

- **It is a web application attack tool first.** Its built-in skills centre on websites and APIs: SQL injection, file upload flaws, sign-in bypass, and reading other users' records by changing an ID.
- **It runs as a team of AI agents.** One sets goals, one plans, several workers act with a real command line, and one writes up each confirmed finding with steps to repeat it. The loop runs until the goals are met or time runs out.
- **It can use almost any AI model**, including models with the safety limits stripped out, and it switches models automatically when one refuses or runs out of quota. Microsoft's point: no single AI company can block it or see all of it.
- **It uses ordinary tools.** Thirteen come built in (nmap, curl, Python and so on). Attackers commonly add eleven more (sqlmap, hydra, Metasploit, hashcat and others).
- **It is still easy to get.** The original developer removed the code in October, but copies remain, and a Chinese company, ThreatBook, now sells commercial access as "ARTEX Pro."

## What it does once it finds a way in

- **Looks for secrets straight away:** `.env` files, configuration files, private keys, the Linux password file, and the cloud service that hands out temporary credentials to servers.
- **Tests what each credential can do,** then maps the organisation through Microsoft Graph.
- **Makes itself permanent** by adding its own credentials to cloud applications, assigning itself privileged roles, and leaving web shells on servers.
- **Moves sideways** by reusing captured passwords over SSH and Windows remote management, and runs the standard Active Directory attacks (Kerberoasting, DCSync).
- **Takes data** by dumping databases and mass-reading cloud storage.
- **Comes back.** After it is cut off, it tries again through new paths, and it runs two or three attack chains at once.

## How you would notice it

Microsoft calls behaviour "the most reliable and durable signal," because attackers change addresses and labels easily. The behaviours:

- **Bursts no person could produce.** Hundreds of requests from one source in a short time. Microsoft's query flags one address requesting 100 or more different pages in a minute with 50 or more errors.
- **A web server starting a command line.** The web server process launching a shell or PowerShell, especially many different commands within five minutes.
- **New script files in web folders.** Files ending `.php`, `.jsp` or `.aspx` appearing in web or upload folders, sometimes several short-lived ones with numbered names, sometimes written by the database.
- **One command reading several kinds of secrets** within ten minutes.
- **Application sign-in failures followed by a success from the same address.** The failure codes are 7000215 and 7000222 (wrong or expired application secret). Microsoft says a success after these "warrants immediate investigation."
- **One address signing in as three or more applications** within an hour.
- **One identity changing an application's credentials and its roles** within an hour.
- **Servers calling out** to webhook or file-sharing services. Microsoft names `webhook.site`, used with rotating addresses.

There are two default labels in web logs, `artex-enrich/` and `norma/`, and one Defender antivirus detection named `Behavior:Win64/ArtexAI`. Useful if seen, but attackers change the labels, so their absence proves nothing.

Microsoft published **no lists of addresses or file hashes** in this post.

## What Microsoft recommends

Microsoft lists 19 items. The ones that match what ARTEX actually does:

1. **Know what you have on the internet,** including what nobody remembers owning.
2. **Put the web application firewall in blocking mode,** not just logging, and add rate limits and bot protection.
3. **Run endpoint protection on every internet-facing server, Linux included.**
4. **Limit where web servers can connect outbound** to only what they need.
5. **Require multi-factor sign-in for everyone,** the phishing-resistant kind for administrators, and block old sign-in methods.
6. **Apply sign-in rules to applications too,** not only to people.
7. **Get secrets out of code.** Replace any secret ever found in code or a configuration file.
8. **Restrict who can register applications and approve their permissions,** and watch for credential and role changes on applications.
9. **Give each application only the access it needs,** so one stolen credential opens one door.
10. **Lock down the places secrets are kept:** key vaults, storage accounts, publishing credentials.
11. **Turn on automatic attack disruption.** At this speed, containment has to happen without waiting for a person.
12. **Collect the logs first.** Microsoft's warning: "An empty result from a hunting query isn't proof that no access occurred if the underlying logs aren't collected." The four it names are sign-in and audit logs (including application sign-ins), Microsoft Graph activity logs, web server logs, and web application firewall logs.

One more idea from the post: **decoys.** Fake systems, fake credentials and deliberate dead ends. Microsoft says these reduced attack traffic to real systems in its own testing. An automated attacker that chases everything can be made to waste its time.

## Italy and Switzerland

Both countries' cyber agencies issued warnings on November 25, as reported by BleepingComputer.

- **Italy (CSIRT Italia)** detected large campaigns in which AI agents found and exploited weaknesses on exposed systems, sometimes with several agents working in parallel to compromise many systems within hours. It says the agents wrote malicious code on the spot to get past endpoint protection.
- **Switzerland (NCSC)** received its first reports "in recent days." Critical infrastructure operators in at least two sectors were hit. Its bluntest line: "In all cyberattacks known to the NCSC, the use of AI agents led to the successful compromise of the victim's IT systems."
- **The way in was ordinary:** weak passwords and known vulnerabilities on exposed systems.
- **Advice:** fewer systems on the internet, faster patching (Switzerland says critical fixes within 24 hours), multi-factor sign-in or passkeys, and least privilege.

ARTEX is one of four frameworks the article lists as involved in recent breaches. It does not say ARTEX was the tool used in any Italian or Swiss case.

## Why this matters for a financial institution

- **The speed sets the response time.** If privileged access can come in under three hours, a detection that waits for the next business day is too late.
- **Applications are identities too.** The ConnectWise case went through application credentials and an already-approved third-party app, not through a person's password.
- **The attack favours the neglected edge:** the old portal, the forgotten test system, the secret left in a configuration file.
- **Being loud is the weakness.** Everything in the list above shows up in logs that most large organisations already can collect. The question is whether they are collected, and whether anyone acts on them in time.

## Limits of this write-up

- **I read the three pages named at the top, not the reports they link to.** That includes the earlier Microsoft, Google, CrowdStrike, Huntress and Wiz reports.
- **Microsoft's alerts are not ARTEX-specific.** Microsoft says the long list of Defender alerts it gives "can be triggered by unrelated threat activity," and that other AI attack frameworks behave in much the same way.
- **Microsoft gives no counts** of victims or affected organisations in this post.
- **The Record reports things Microsoft's post does not say.** It says the New York Times and NextGov reported ARTEX was allegedly used in attacks on U.S. intelligence agencies, and it describes the ConnectWise attackers as Chinese state-backed. I have not read those reports, and the Microsoft post itself does not name a country for Storm-0940.
- **The hunting queries are in Microsoft's post in full.** They are written for Microsoft Defender and Microsoft Sentinel and are not reproduced here.

## Next reading

- Microsoft, "Threat actors use agentic AI tooling to find and abuse exposed secrets," November 5, 2026
- Microsoft, "ARTEX abuse expands as cybercriminals target financial sector," November 6, 2026
- Google Threat Intelligence Group, "ARTEX and Friends: Enter Agentic Offensive Frameworks"
- Huntress, "AI, Scripts, Operator: Inside the ConnectWise Attack"
