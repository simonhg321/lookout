Attackers are now using AI agents to run intrusions faster than a person can. Leadership asked for a clearer, earlier view of that threat, in language the whole team can use. Lookout is my answer to that request. It is small, it is new, and it will change as you tell me what is useful.

— Simon

## What is Lookout?

A place where our team can read short, plain-English write-ups of AI-enabled threats and other security news that matters to a financial institution. It has two parts:

- **Write-ups:** an advisory or report, reduced to what happened, why it matters to us, and what to do. They sit on two shelves. **Attack** covers what adversaries are doing and how to spot it. **Fix** covers the flood of newly found flaws, the rush to fix them, and what goes wrong when fixes are rushed.
- **Feed:** headlines collected every 30 minutes from public security sources, scored for relevance so the important ones rise to the top.

## Why build it?

Because the advisories are long, there are a lot of them, and the people who most need the point often have the least time to dig for it. The first write-up is a good example: a 13-page FBI notice about an AI agent framework called ARTEX that took some intrusions from first scan to privileged access in under three hours. The page here says that in two minutes of reading.

I was asked to help the team stay ahead of this. I would rather over-share early than have someone learn about a threat from an incident.

## Can I trust what it says?

Trust it the way you would trust a sharp colleague's summary: useful, and worth checking before you act on it.

- Every write-up names its sources at the top, with a link wherever a public one exists. If a decision rides on a detail, read the source.
- Each write-up ends with a "limits" section that says what was not read or could not be confirmed.
- Scores are based on a headline and a short summary only. A dull headline on an important story will score low. Use the score to decide what to read first, never as a verdict.
- If you find an error, tell me. I will fix it and say so on the page.

## Does the AI act on its own?

No. The scoring model has no tools and no access to anything. It can only return a number, a sentence and a few topic labels, and those are checked before they are stored. It cannot post a write-up, change a page, send a message, or reach any of our systems. Nothing is marked ready without a person.

That matters because headlines come from the open internet, and text on the internet can be written to manipulate an AI that reads it. Lookout is built on the assumption that someone will try.

## Where does the information come from?

Public sources only. The feed reads FBI IC3, CISA, Microsoft, Google Threat Intelligence, SANS, Krebs on Security, BleepingComputer, The Record, The Hacker News and Axios. The list is on the Sources page and you can suggest more. Write-ups also draw on published news reporting, such as Bloomberg, American Banker and Fortune, named at the top of each one.

## What should never go in Lookout?

Anything internal. No incident details, no system names, no customer or member information, no findings from our own environment, and nothing marked TLP:AMBER or TLP:RED. Lookout runs outside our network and is for public information only. Internal discussion of a write-up belongs in our normal channels.

## What leaves Lookout and goes to the AI provider?

Public headlines and their public summaries, for scoring. Nothing about our organization, our systems or the people reading the site is sent.

## Who can read it, and who can change it?

Anyone with the link can read. Changes need a login, which today is only me. The site is not listed in search engines. If we ever need to hold more sensitive material, the whole site can be put behind the login in one step.

## How do I ask for a topic or flag something?

Send me the link or the document and one line on why it caught your eye. If you saw a headline in the feed that deserves a full write-up, tell me which one. Requests from the team go to the front of the queue.

## What is next?

- Tune the scoring with your feedback on what it over- and under-rates. Scoring went live on November 24.
- A second ARTEX write-up from the Microsoft and Mandiant reports the FBI notice was built on.
- A weekly "five things worth your time" summary.
- Whatever you tell me is missing.

## What this is not

It is not a replacement for our threat intelligence function, our vendors' feeds, or our incident process. It is not monitoring anything. It is an awareness tool: a way to make sure that when something like ARTEX appears, the people who need to know have read about it in plain words the same week.
