**Sources:** Bloomberg, "Banks Sprint to Fight AI Threats With Fixes That Risk Outages," by Denitsa Tsekova and Jordan Robertson, November 25, 2026. American Banker, "A week on, Chase still hasn't explained its outage," November 24, 2026. Fortune, "Behind the recent wave of IT outages: AI is driving an unprecedented number of software patches," November 18, 2026, updated November 20. CBS News, November 14, 2026, and NBC News, November 16, 2026. CVE count by Jerry Gamblin, RogoLabs, November 19, 2026.

## The short version

In one week in November, Microsoft's email went down, every departing flight in the United States was held on the ground, and many Chase customers had trouble moving money. A lot of people concluded the country was under attack, or that AI had got loose.

Here is what the record shows so far.

- **No one has found evidence that any of the three was an attack.** Every company and official who has spoken on the record says so. The FAA and Chase reviews are not finished.
- **The best evidence so far is that all three were changes that went wrong.** Microsoft has said so about its own outage. For the FAA and Chase, that rests on one official's remark and on unnamed sources.
- **AI is the backdrop, not the proven cause.** AI tools are finding old software flaws far faster than before, and banks say they are patching faster than they can test. Whether that hurry played a part in any of these three outages has not been shown. Microsoft and Chase both say AI was not involved in theirs.
- **That the Chase outage came from a flawed update is widely reported but not confirmed by Chase.** Bloomberg, an FBI official and a senator's office all point that way.

A patch is a small software change that fixes a specific flaw. This is the first write-up on Lookout's **Fix** shelf. The Attack shelf covers what adversaries are doing. This shelf covers the other half of the same problem: the flood of newly found flaws, the rush to fix them, and what goes wrong when fixes are rushed.

## The three outages

**Microsoft, November 12 and 13.** Outlook email and other Microsoft 365 services.

- *On the record:* Microsoft's president, Brad Smith, said on November 22, "It wasn't a cyberattack," and that it "was not linked to A.I." He called it "a perfect storm of software that was updated four months earlier." Microsoft's report, dated November 20, says the faulty change began rolling out in July and "was not caused by AI tooling."
- *In conflict:* On November 18, Fortune reported that Microsoft's chief executive, Satya Nadella, blamed recent outages, including this one, on a rush to patch flaws AI had uncovered. That is Fortune's summary of his remarks, made before the report came out, and it does not match the report.

**The FAA ground stop, Friday November 13.** About five hours. 9,159 flights canceled and 7,190 delayed that day, by FlightAware's count.

- *On the record:* The Transportation Secretary, Sean Duffy, said routers (the devices that pass data around a network) became overloaded with data and began giving inconsistent information, and "we shut the system down." The FAA said the stop was ordered "for reasons of safety."
- *On the record:* The Homeland Security Secretary, Markwayne Mullin, said, "There is actually no cyberattack," adding, "We're still working through that process." He also said there was no connection to the Microsoft outage.
- *On the record, hedged:* Mullin said new security patches put into the old system appeared to overwhelm its routers. That is CBS's summary of his briefing; only the word "overwhelm" is quoted.
- *Reported, unconfirmed:* Unnamed officials told CBS the FAA's early finding is that the fault was limited to routers built between 2001 and 2006. Other unnamed sources told CBS an update to the network caused it to restart. CBS said its sources gave conflicting accounts. These have not been reconciled.

**Chase, Monday November 16.** From Monday morning, by one account, until about 6:30 p.m. Eastern, when Chase said transactions were posting normally.

- *On the record:* Chase said it was "a temporary issue related to a software bug in on-premise hardware systems" (meaning computers the bank runs itself, not a cloud service) and that there was "no evidence this is cyber-related." It said other banks were slowed only where they were on the other end of a Chase transaction.
- *On the record:* Chase said it did not use AI to find the bug or to fix it.
- *Reported, unconfirmed:* An unnamed FBI official told NewsNation, as reported by American Banker, that the incident traced to a software release Chase rolled out that day, with no sign of malicious activity.
- *Reported, unconfirmed:* Unnamed sources told Bloomberg the bank found a bug in its IBM mainframe software in July and rushed in an update, which caused new problems and had to be removed. (A mainframe is the large central computer that many banks still run their core records on.) Bloomberg does not say when the update went in, or that the bug was a security flaw.
- *Not answered:* Whether that release was a security patch. Chase has not said. The Treasury Secretary, Scott Bessent, said on television that patches "may cause a glitch, which is what happened last week." His department did not answer questions about what that was based on.

## Three piles

**On the record.** No company or official has found evidence of an attack in any of the three. Microsoft says its outage was a faulty software change. The President and the Director of National Intelligence have both said the causes were separate.

**Reported but not confirmed.**

- That the FAA failure was triggered by new security patches (one Cabinet secretary, hedged) or by a network update (unnamed sources).
- That the Chase outage was a software release (an unnamed FBI official) and a flawed mainframe update (Bloomberg's unnamed sources).
- That bank chief executives and the NSA told Congress that AI-driven patching was to blame for their outages. Fortune relays this from another outlet, the Washington Sun. A spokesperson for Senator Mark Warner separately told Fortune that botched patches were linked to the bank outages and to an outage of an internal NSA communications system.

**Rumor.** That the three outages were one coordinated event. That a rogue AI system itself took these systems down. That Chase or its suppliers were hacked. I found no on-the-record source for any of these.

## The flood behind the hurry

Whatever caused these three, the hurry is real, and the numbers explain it.

- **The first 100,000 publicly recorded software flaws took 6,783 days to accumulate,** from September 1999 to April 2018. **In 2026 it took 322 days,** from January 1 to November 18. That count is Jerry Gamblin's, from the CVE list, the public catalog where software flaws are given an ID number.
- **More than 17,000 flaws were recorded in October alone,** about four times the number in October 2025, according to Bloomberg, citing U.S. government figures.
- **Citigroup's chief executive, Jane Fraser,** says the volume of patches moving through the world's technology is "five- to 10-fold what we've ever seen before," and adds: "We should be expecting for a while some more downtime, some more outages in different areas."
- **Bank of America's chief executive, Brian Moynihan,** said on television: "We're doing what they call patching, and that's what's causing some of this activity, because you've got to patch in real time, you've got to patch very quickly."
- **Bank of America** has nearly 3,500 full-time security staff, the bank told Bloomberg, and brought in 1,000 contractors to help the wider organization with patching and upgrades.
- **Wells Fargo** says it has found thousands of flaws using Mythos, an AI model from Anthropic that is good at finding software flaws.

One caution about these counts. **They measure flaws found and recorded, not flaws used in attacks.** A flood of newly found flaws is a workload problem first. It becomes a break-in only when someone exploits one before it is fixed.

## Why the fixing breaks things

Bloomberg's reporters put the change in habit plainly. A few years ago firms would take days or even weeks to make sure a fix did not disturb other systems. Now, they write, IT teams "patch first and ask questions later."

- **Old systems, poorly mapped.** Banks are built from mergers, decades-old code and many suppliers. As Jeff McMillan, a former head of AI at Morgan Stanley, told Bloomberg, "you're sitting on top of a code base that you don't fully understand."
- **Too many changes to test.** Cliff Steinhauer of the National Cybersecurity Alliance told Fortune, "We don't always have time to fully test every update because there are so many."
- **Fewer people who know the old systems.** Bill Woodcock, who runs an organization that operates core internet infrastructure, told Bloomberg that layoffs have left the experience needed to handle surprises "pretty thin on the ground."

## Why this matters for a financial institution

- **None of this is a reason to slow down on the Attack shelf's list.** Most of that list is not patching at all: knowing what is exposed to the internet, strong sign-in, getting secrets out of code, collecting logs, limiting what each account can do. Those carry little risk of an outage.
- **Where the Attack shelf does call for patching, it means fast.** Switzerland's cyber agency says critical fixes within 24 hours. India's says attackers used newly published flaws as soon as they became public. In the Check Point campaign, attackers moved inward using flaws that had been public since 2020 to 2024.
- **The banks in this story are not doing too much.** Bank of America has nearly 3,500 security staff and 1,000 extra contractors, and Citigroup's chief executive accepts downtime as the price. Peers are putting heavy resources into this and still breaking things. That is an argument for more skilled people and better testing, not for less effort.
- **A security team that causes an outage has also failed.** Leadership should see both risks side by side, which is what the two shelves are for.

## Telling an emergency from a backlog

This part is Lookout's view, not a source's, and it is short on purpose. How fast to fix a given system is a decision for the people who run it.

- **Sort before you sprint.** The established test is exposure and known use: is the system reachable from the internet, and is the flaw on CISA's public list of flaws known to be exploited? If yes to either, it is an emergency. If neither, it can go through normal testing.
- **On an outage day, ask "attack or patch?" and wait for the answer.** In November the answer, as far as anyone has shown, was a change that went wrong, not an attack.

## Limits of this write-up

- **The causes are not final.** The FAA investigation is open and Chase has given no root cause.
- **Two articles I wanted could not be read** (Axios and Cybernews; both refused automated access). Reports that the Homeland Security Secretary suggested AI might be behind the outages come from those, so that point is left out here. His remark about patches, above, is from CBS.
- **Some statements are second-hand.** The FBI official spoke to NewsNation and the Congress claim comes from the Washington Sun. I read neither; I read American Banker's and Fortune's accounts of them.
- **Fortune's article says Bank of America and Wells Fargo also "suffered outages."** NBC reported delays at Wells Fargo and nothing at Bank of America, and Chase says other banks were slowed only by its own problem.
- **I read the news reports, not the underlying documents:** Microsoft's incident report, the FAA's findings and Chase's statements are quoted as the reporters gave them.
- **I could not find a public link to the Bloomberg article.** It is named at the top by title, authors and date.
- **This page will be updated** when the FAA and Chase publish their findings.
