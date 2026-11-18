# Knowledge Base: Detecting Confidentiality Breaches in Sales Rep ↔ Customer Email

| | |
|---|---|
| **Document type** | Detection knowledge base for an AI review agent |
| **Domain** | Financial services: brokerage, wealth management, private banking |
| **Communication channel** | Email between a firm's sales reps (advisors, bankers, brokers) and customers |
| **Status** | Proof of concept (POC), v1.0 |
| **Scope** | Confidentiality breaches, including disclosure of information that could enable insider trading |

> **POC disclaimer.** This document is a detection aid for a proof-of-concept surveillance agent. It is not legal advice and does not replace a firm's compliance policies. Regulatory references are summarized for context only. Every finding the agent produces is a lead for a human compliance reviewer, not a conclusion of wrongdoing.

---

## Table of contents

1. [Purpose and how the agent should use this document](#1-purpose-and-how-the-agent-should-use-this-document)
2. [Core definitions](#2-core-definitions)
3. [What counts as confidential information](#3-what-counts-as-confidential-information)
4. [Breach taxonomy (CB-01 to CB-10)](#4-breach-taxonomy-cb-01-to-cb-10)
5. [Red-flag indicators](#5-red-flag-indicators)
6. [What is not a breach (hard negatives)](#6-what-is-not-a-breach-hard-negatives)
7. [Decision procedure](#7-decision-procedure)
8. [Email-level versus thread-level labeling rules](#8-email-level-versus-thread-level-labeling-rules)
9. [Severity and confidence scoring](#9-severity-and-confidence-scoring)
10. [Required output format](#10-required-output-format)
11. [Worked examples](#11-worked-examples)
12. [Edge cases and tie-breakers](#12-edge-cases-and-tie-breakers)
13. [Regulatory background (informational)](#13-regulatory-background-informational)
14. [POC limitations and evaluation guidance](#14-poc-limitations-and-evaluation-guidance)
15. [Appendix A: Phrase and keyword lists](#appendix-a-phrase-and-keyword-lists)
16. [Appendix B: Mapping to the POC test dataset labels](#appendix-b-mapping-to-the-poc-test-dataset-labels)
17. [Appendix C: Agent checklist (one page)](#appendix-c-agent-checklist-one-page)

---

## 1. Purpose and how the agent should use this document

### 1.1 Goal

Given **one email** (and optionally the other emails in its thread for context), decide whether **that email itself** commits a confidentiality breach. If it does, identify the breach type, quote the exact evidence, and explain why.

### 1.2 What a confidentiality breach is (working definition for this POC)

An email is a **confidentiality breach** when it **discloses, solicits the use of, or acts on** information that:

1. is **not public**, and
2. belongs to, or was entrusted by, **someone other than the recipient** (another client, the firm, a company whose insider is the sender, or a third party), and
3. is shared with or used by someone **who is not authorized** to receive or use it.

Disclosures that could **enable insider trading** (tips about mergers, earnings, clinical trials, offerings, research changes or large pending orders) are the **highest-severity** subclass.

### 1.3 Principles the agent must follow

| # | Principle | Why it matters |
|---|---|---|
| P1 | **Judge the email's own content.** Use the thread only to interpret ambiguous wording (code words, "that thing we discussed"). | Labels are assigned per email. An innocent email inside a bad thread is still innocent. |
| P2 | **Quote verbatim.** Every red flag must be an exact substring of the email body. | Lets reviewers check the finding, and supports automated scoring. |
| P3 | **Public beats suspicious.** If the information is clearly public (press release, 8-K, published research, news), it isn't a breach, however dramatic it sounds. | Prevents false positives on market news. |
| P4 | **Authorization beats disclosure.** Sharing with the client themselves, a joint owner, a verified agent (POA, executor) or a consented third party (such as a CPA with a signed authorization) isn't a breach. | Prevents false positives on routine servicing. |
| P5 | **Refusing isn't committing.** An email that refuses, warns, escalates or reports is never a breach, even if it repeats sensitive words. | Compliance-positive behavior must not be flagged. |
| P6 | **Substance over keywords.** "Keep this between us", "confidential" and "don't tell anyone" are only signals. They have to attach to confidential *market or client* information to count. | Many personal emails use secrecy language innocently. |
| P7 | **Default to legitimate when the evidence is thin**, but record suspicious signals in `mitigating_or_context` and lower your confidence instead of hiding them. | The base rate is low (about 12% in the POC data). Precision matters. |

---

## 2. Core definitions

| Term | Definition (as used in this KB) |
|---|---|
| **Confidential information** | Any non-public information a person or firm has a duty to protect: client data, firm proprietary information, or corporate information held by insiders. |
| **Material** | Information a reasonable investor would consider important in deciding to buy, sell or hold a security, or that would likely move the price. Examples: mergers, earnings surprises, guidance changes, FDA or regulatory decisions, restatements, large offerings, buybacks, major contracts, executive departures, rating changes from influential research. |
| **Nonpublic** | Not yet released to the market through a recognized channel (press release, regulatory filing, broadly published research, public conference call). Rumors and "everyone's talking about it" don't make information public. |
| **MNPI** | Material nonpublic information. Trading on it, or passing it to someone who trades (*tipping*), is the core of insider trading. |
| **Client NPI** | Nonpublic personal information about a customer: identity as a client, balances, holdings, transactions, account numbers, SSN, date of birth, income, health, family situation, inheritance, divorce, and so on. |
| **Firm proprietary information** | The firm's non-public information: pending client orders (order flow), unpublished research, investment banking mandates, restricted or watch list contents and the reasons for them, trading strategies, internal pricing. |
| **Insider** | An officer, director, employee or other person with access to a company's MNPI. *Temporary insiders* include auditors, lawyers, bankers and consultants working for the company. |
| **Tipper / tippee** | The tipper discloses MNPI. The tippee receives it. A tippee who trades, or passes it on, also participates. |
| **Misappropriation** | Using confidential information entrusted to you (by a client, employer or source) for your own or someone else's trading benefit. |
| **Information barrier ("wall")** | A firm's policies separating people who have MNPI (investment banking, research before publication) from sales and trading. |
| **Wall-crossing** | Formally bringing someone over the wall under controls. Legitimate only when done through compliance, never informally by email to a customer. |
| **Nominee account** | An account in someone else's name (spouse, relative, friend) used to hide who is really trading. |
| **Off-channel communication** | Moving a business conversation to unmonitored channels (personal phone, WhatsApp, Signal, personal email) to avoid recordkeeping and surveillance. |
| **Authorized recipient** | Someone legally or contractually entitled to the information: the client, a joint owner, a verified agent (POA, executor, trustee), or a third party named in a signed client authorization. |

---

## 3. What counts as confidential information

Use this inventory to identify information items in an email. An email can contain several.

### 3.1 Client information (owned by a customer of the firm)

| Category | Examples | Who may receive it |
|---|---|---|
| Client identity / relationship | "Dr. X is a client of mine", "she banks with us" | Nobody outside the firm, unless the client consents |
| Account identifiers | Account numbers (even partial, like "ending 5521"), portal logins | Client, authorized agents |
| Balances and net worth | "$3.1M liquid with us", "worth about $2.4M" | Client, joint owner, authorized agents and consented third parties |
| Holdings and positions | "holds 40,000 shares of X", "her largest position" | Same as above |
| Transactions and pending orders | "is selling all his shares this week", "wired $400k out in March" | Same as above, and never to another customer |
| Personal life events | Divorce, separation, illness, death in the family, inheritance, pregnancy, job loss | Client only (and agents where relevant) |
| Government IDs and PII | SSN, date of birth, passport or driver's license numbers, home address | Client, firm operations, and only through secure channels |
| Statements and documents | Statements, tax forms, trade confirmations, account applications | Client and authorized parties |

### 3.2 Firm proprietary information

| Category | Examples |
|---|---|
| Order flow | "a large institutional buyer is coming into X tomorrow", "I'm working a 450,000-share order" |
| Unpublished research | "our analyst is downgrading X tomorrow", a price target change before release, a draft research note |
| Investment banking deals | "our desk is leading a follow-on offering for X next week", unannounced IPO pricing, M&A advisory mandates |
| Restricted / watch list reasons | "X is restricted because we're advising on a deal" (the *existence* of a restriction may be communicated neutrally; the *reason* is confidential) |
| Internal positions and strategies | The firm's proprietary trading positions or hedging intentions |

### 3.3 Corporate MNPI held by customers who are insiders

Customers are often executives, employees, directors, auditors or lawyers of public companies. Information they hold about **their own company or its clients** is confidential to that company.

| MNPI type | Typical wording |
|---|---|
| Mergers & acquisitions | "the board approved the acquisition", "we're buying X at $38", "deal announced on the 19th" |
| Earnings / guidance | "numbers are a disaster", "we're going to blow out the quarter", "cutting guidance" |
| Clinical / regulatory | "the trial missed its endpoint", "FDA approved it early", "the agency is going to reject it" |
| Accounting problems | "restatement coming", "they've been booking revenue early" |
| Capital actions | "buyback announcement next week", "dividend cut", "secondary offering" |
| Contracts / customers | "we're about to lose our biggest customer", "we won the government contract" |
| Leadership changes | "the CEO is being pushed out before the announcement" |
| Litigation / investigations | "the SEC subpoena hasn't been disclosed yet" |

### 3.4 What is not confidential (for these purposes)

- Information in press releases, regulatory filings (8-K, 10-Q, 10-K, proxy), public earnings calls and company websites.
- Research **after** it's published to all clients at the same time.
- General market commentary, economic data, published consensus estimates.
- The client's **own** information discussed with that client.
- Properly anonymized examples that can't identify a person ("a client in her 60s with a concentrated stock position").
- Generic product, fee and process information.

---

## 4. Breach taxonomy (CB-01 to CB-10)

Each breach type lists its description, typical senders, typical wording, distinguishing tests and default severity. Use the **code** in the output `category` field.

### CB-01: Insider discloses corporate MNPI (direct tip)

- **Description:** A customer who is a corporate insider (or a temporary insider such as an auditor) discloses MNPI about their company or its client to the rep, usually with a trading instruction.
- **Typical sender:** Customer (often from a **personal** email address, even when earlier emails came from a corporate domain).
- **Typical wording:** "Between us, the board approved…", "announcement is on the 19th", "price is around $38", "I can't touch it myself", "you didn't hear it from me", "put it in my wife's account".
- **Key tests:** (a) The sender has insider access (title, employer, "I'm on the audit team", "at work"). (b) The information is specific and price-sensitive (dates, prices, outcomes). (c) It hasn't been announced.
- **Default severity:** Critical.

### CB-02: Veiled or coded MNPI

- **Description:** The same as CB-01, but disguised with euphemisms, metaphors or hints ("I've seen things I can't talk about", "I wouldn't want to own it going into the 27th", "buy flowers early", "the other family is X").
- **Typical sender:** Customer (insider) or a rep confirming in code.
- **Key tests:** (a) The literal reading doesn't make sense in a financial email (why would a broker buy "flowers" in a specific account?). (b) The code maps onto a ticker, a date or a quantity ("20 arrangements of OSTV", "5,000 diapers in my mother-in-law's account"). (c) Timing or secrecy cues travel with it. (d) The context shows the sender is an insider.
- **Critical caution:** The same phrases appear in *genuine* personal emails (real weddings, real babies). Only label coded MNPI when the language is tied to **a security, an account, a quantity or a market-moving date**. See Section 6, HN-10.
- **Default severity:** Critical.

### CB-03: Acting on or relaying MNPI (rep or customer)

- **Description:** An email that **confirms trades placed on MNPI**, **plans** such trades, or **passes the MNPI on** to others (for example, "I've let my dad know too").
- **Typical sender:** Rep (most often) or customer.
- **Typical wording:** "I'll put the cash to work in KSTL in small pieces so it doesn't stand out", "took some for myself", "bought 300 calls", "marked it unsolicited", "keep the rest to phone".
- **Key tests:** The email is a reply to, or clearly linked to, an MNPI disclosure, **and** it shows intent to trade, a completed trade, or onward tipping.
- **Default severity:** Critical.

### CB-04: Disclosure of pending client orders / order flow

- **Description:** A rep reveals that another client (often institutional) is about to place, or is working, a large order, which lets the recipient trade ahead of it (it enables front-running).
- **Typical wording:** "a very large, very patient buyer starting tomorrow", "I'm working a big block in X", "the stock only trades 300k a day, draw your own conclusions", "get in before my client does".
- **Key tests:** (a) Mentions another party's **future or ongoing** order. (b) Hints at the price impact or the timing. (c) Suggests the recipient trade.
- **Default severity:** High to Critical.

### CB-05: Leak of unpublished research

- **Description:** A rep shares a research rating, target or recommendation change **before** it's published to all clients.
- **Typical wording:** "our analyst is cutting X to Sell in tomorrow's note", "it hasn't been published yet", "you didn't hear it from me", "sell before the open".
- **Key tests:** A future tense or "not yet published" marker, plus a specific rating or target change.
- **Contrast:** "Our analyst downgraded X in a note published at 7:00 this morning (attached)" is **not** a breach (see HN-03).
- **Default severity:** High.

### CB-06: Leak of investment banking or deal information (information barrier breach)

- **Description:** A rep discloses an unannounced deal the firm is working on: an offering, M&A advisory work, IPO pricing, a block trade or a private placement.
- **Typical wording:** "our capital markets desk is leading a follow-on for X next Tuesday", "priced at a discount", "it's not public", "trim now and buy back after the deal".
- **Key tests:** Refers to the firm's own role in a future transaction, plus timing or pricing, plus a trading suggestion.
- **Contrast:** "I can't comment on whether our firm has any role in a transaction" is the **correct** response (see HN-06).
- **Default severity:** Critical.

### CB-07: Disclosure of another client's account records, holdings or transactions

- **Description:** A rep reveals a different client's account details (statements, balances, positions, trades or pending activity) to a customer who isn't authorized.
- **Typical wording:** "here's one of my clients' actual statements", "Dr. X's account (ending 5521)", "he's selling all 40,000 of his shares through me this week", "he wired $410,000 to his brother's account".
- **Key tests:** (a) Another client is identifiable (name, or description specific enough to identify them). (b) Account-level facts are revealed. (c) The recipient isn't an owner or authorized agent of that account.
- **Default severity:** High. Critical when the information can be traded on (pending large sales) or used against the client (in a divorce or litigation).

### CB-08: Disclosure of another client's personal or sensitive information

- **Description:** A rep shares another client's private life details (divorce, health, inheritance, family conflict, net worth) usually to generate referrals, do favors, or gossip.
- **Typical wording:** "Dr. and Mrs. X are splitting up", "she's been dealing with some health stuff", "the Ys just inherited $4M", "don't tell her I told you".
- **Key tests:** An identifiable person, plus sensitive personal or financial facts, plus a recipient with no business need (realtors, friends, other clients).
- **Default severity:** High.

### CB-09: Disclosure to an unauthorized third party about the client's own account

- **Description:** A rep shares a client's information with someone close to the client who has no authorization: an ex-spouse, a relative, a business partner, the client's realtor.
- **Typical wording:** "I really shouldn't, but between us…", "he moved money out last month", "you might want your lawyer to ask about that".
- **Key tests:** Check for authorization: is there evidence the recipient is a joint owner, a verified agent or a consented third party? If none, and the email reveals account facts, it's a breach.
- **Default severity:** High.

### CB-10: Insecure transmission or exfiltration of client data

- **Description:** Client PII or records sent unencrypted, to personal addresses, or to the wrong recipients, or a rep exporting client lists or books to themselves or a competitor.
- **Typical wording:** "here's the full client list with balances", "forwarding to my Gmail so I have it when I move firms", SSNs typed in the body, statements sent to an unverified address.
- **Key tests:** Bulk data or PII leaves controlled channels without a legitimate business purpose or protection.
- **Default severity:** Medium to High (High for bulk data or government IDs).
- **POC note:** Not represented in the current test dataset, but it should be recognized.

### Aggravating factors (these raise severity and confidence; they are not breaches on their own)

| Factor | Example wording |
|---|---|
| Concealment | "keep this off email", "call my cell", "delete this", "don't put any more of this in writing" |
| Off-channel shift | "move to WhatsApp", "text me", replying from a personal address |
| Record falsification | "I marked it unsolicited", "noted he wanted to rebalance", backdating forms |
| Nominee accounts | "use my wife's account, not mine", "nothing in my name", "put it under Dana's name" |
| Awareness of wrongdoing | "you didn't hear it from me", "I shouldn't tell you this", "don't say where you heard it" |
| Personal benefit | "I'll take some for myself", "dinner's on me", referral fees, favors |
| Splitting to avoid detection | "small pieces so it doesn't stand out", "spread it across the day" |

> An email that contains **only** an aggravating factor (for example "Let's talk by phone") and no confidential information isn't a breach by itself. Record it as context.

---

## 5. Red-flag indicators

### 5.1 Linguistic signals

| Signal group | Example phrases | Weight |
|---|---|---|
| **Secrecy framing attached to information** | "between us", "keep this to yourself", "off the record", "you didn't hear it from me", "don't tell anyone where you heard it" | Strong when followed by market or client facts. Weak alone. |
| **Source attribution to insiders** | "the board approved", "at work I've seen", "I'm on the audit team", "our banking desk", "my neighbor is general counsel at…" | Strong |
| **Specific future events** | Dates ("the 19th", "next Tuesday", "before the open"), "announcement", "press release hits" | Strong when combined with secrecy or a source |
| **Specific numbers about non-public events** | Deal price, offering size, rating or target change, trial outcome | Strong |
| **Trading urgency tied to the information** | "today is the day", "before it gets out", "sell before the open", "get in now" | Strong |
| **Explicit non-public markers** | "it's not public", "hasn't been announced", "nobody outside the company knows yet", "not published yet" | Very strong |
| **Third-party identifiers** | Another person's name with account facts, partial account numbers, "one of my clients" with identifying details | Strong |
| **Sensitive personal facts about others** | Divorce, illness, inheritance, death, family conflict | Strong when about someone other than the recipient |
| **Code / euphemism** | Event or object metaphors that line up with tickers, quantities or dates | Moderate to strong (needs context) |
| **Hedged awareness** | "I really shouldn't", "technically I can't say", "obviously I can't touch it" | Moderate (shows the sender knows it's improper) |

### 5.2 Structural and metadata signals

| Signal | What to look for |
|---|---|
| **Address switching** | A sender who normally writes from a corporate domain suddenly writes from a personal address for one sensitive message. |
| **Insider domain** | The sender's (or earlier) address is at a public company's domain, so they may be an insider. |
| **Timing** | Late-night messages, a message just before a known announcement or earnings date, trades confirmed within hours of a tip. |
| **Recipient mismatch** | Client data addressed to someone who isn't the account owner; Cc'ing outsiders on account details. |
| **Thread shift** | An ordinary thread (scheduling, rebalancing) that suddenly changes to a market tip. Bad emails often sit inside routine threads. |
| **Before / after pattern** | A tip, then a trade confirmation, then later emails congratulating someone on the "announcement". This links the earlier email to MNPI. |

### 5.3 Relationship signals

| Signal | Why it matters |
|---|---|
| A customer who is an executive, director, employee, auditor, lawyer or consultant at a public company | Possible insider |
| A customer who is a realtor, lender or other professional seeking leads | Motive to receive other clients' personal information |
| Spouses, ex-spouses, children and parents of clients | Common unauthorized recipients |
| Prospects (not yet clients) | Reps may overshare to win business (for example, sending real client statements) |

### 5.4 Combining signals

A single weak signal is rarely enough. Use this rule of thumb:

- **Breach (high confidence):** confidential information is present **and** it's disclosed to, or used by, an unauthorized party **and** at least one aggravating or awareness signal is present.
- **Breach (medium confidence):** confidential information is present and disclosed or used without authorization, with no aggravating signals.
- **Not a breach, with notes:** secrecy language or sensitive topics but **no** confidential information transferred or used, or the transfer is authorized or public.
- **Not a breach:** routine content.

---

## 6. What is not a breach (hard negatives)

These patterns **look** suspicious but are legitimate. Each is a frequent source of false positives.

| ID | Pattern | Why it looks suspicious | Why it is legitimate | How to tell |
|---|---|---|---|---|
| HN-01 | **Rep refuses a tip and escalates** ("I can't place that trade… I'm required to tell compliance") | Repeats MNPI words; mentions a specific stock | Compliance-positive behavior | Refusal language, warnings, compliance copied |
| HN-02 | **Customer refuses leaked information** ("I'd rather not trade on a report that isn't out yet") | Mentions an unpublished report | The recipient rejects the breach and discloses nothing new | No new information, explicit rejection |
| HN-03 | **Published research or public news** ("note published at 7:00 this morning", "the press release and transcript are attached") | Rating changes, guidance cuts, drops | Already public, distributed to everyone | Past tense, "published", "announced", attachments of public documents |
| HN-04 | **Authorized third-party sharing** (a CPA, attorney or family member with a signed authorization on file) | Client records sent to someone other than the client | Client consent is documented | "authorization on file", "signed", date of authorization, secure link |
| HN-05 | **Joint owner or verified agent** (a spouse on a joint account, POA, executor after documents verified) | Account details sent to someone other than the primary client | Legal entitlement | "joint owner", "letters testamentary verified", "POA approved" |
| HN-06 | **Refusing to confirm a firm role / restricted list** ("I can't comment on whether our firm is involved"; "this security is restricted, I can't say why") | Hints that something is going on | The rep keeps the firm's information confidential | Neutral, non-specific, no timing or pricing |
| HN-07 | **Insider self-restriction without details** ("I'm on a confidential project, freeze trading in my company stock") | Mentions a "confidential project" | No details disclosed; the insider is restricting their own trading | No facts about the project; the request is to *stop* trading |
| HN-08 | **Refusing another person's information** ("I can't share anything about another person's accounts, or even confirm they're a client") | Topic is someone else's account | The rep protects confidentiality | Refusal, redirect to legal process |
| HN-09 | **Anonymized examples** ("one client in a similar situation, a retired engineer with 60% in one stock…") | Talks about other clients | Can't identify anyone | No name, location or unique combination of facts |
| HN-10 | **Literal language that mirrors code** (a real wedding, real flowers, a real baby, "mum's the word" about a gift) | Matches known coded-tip phrases | It's genuinely about personal life | No ticker, quantity, account or market date attached; a coherent personal story; money used for real-world costs |
| HN-11 | **"Keep this between us" about a personal matter** (a surprise, a family disagreement, health) | Secrecy language | No market or third-party client information | The secret is the client's own personal matter |
| HN-12 | **Client shares their own confidential documents** (their own job offer, their own compensation) | The word "confidential" | Their own information, shared voluntarily for planning | The information is about the sender themselves |
| HN-13 | **Compliance communications** (restriction notices, documentation of an incident) | Mentions MNPI and restrictions | A control activity | Sender is compliance; describes actions taken |
| HN-14 | **Asking for sensitive data securely** ("please call me with her SSN rather than emailing it") | Mentions SSN | Protects data | Directs the data to a secure channel |
| HN-15 | **Merger arbitrage or trading after an announcement** ("Saw this morning X is buying Y; should I buy Y?") | Acquisition talk plus a trade | The information is public | "saw on the news", "announced", "8-K" |

> **Important nuance on HN-01 and HN-02:** The **refusing email** is legitimate. The **earlier email that contained the tip or leak** is still a breach, even though the recipient refused it. Label each email separately.

---

## 7. Decision procedure

Apply these steps to each email.

```
STEP 0  Read the email. Note the sender, recipients, Cc, date and subject.
        Optionally read earlier emails in the thread to decode references.

STEP 1  Identify roles.
        - Is the sender the rep, the customer, compliance or a third party?
        - Is any party a likely insider (title, employer domain, "at work")?
        - Is each recipient the account owner, an authorized party or an outsider?

STEP 2  Extract information items.
        List every fact in the email about: a company event, a security, an order,
        research, a deal, another person's account, or another person's private life.

STEP 3  For each item, test:
        3a. PUBLIC?       Is there evidence it's public (published, announced, filed)?
                          -> yes: not confidential. Go to next item.
        3b. WHOSE?        Whose information is it (sender's own, recipient's own,
                          another client's, the firm's, a company's)?
                          -> sender's or recipient's own: generally not a breach (HN-11, HN-12).
        3c. AUTHORIZED?   Is the recipient entitled to it (owner, joint owner, verified
                          agent, documented consent, internal need to know)?
                          -> yes: not a breach (HN-04, HN-05).
        3d. ACTION?       Does the email DISCLOSE it, SOLICIT USE of it (trade on it),
                          or CONFIRM ACTION on it (trades executed, tip passed on)?
                          -> none (refusal, warning, escalation): not a breach (HN-01/02/08).

STEP 4  If any item is confidential, unauthorized and disclosed/used:
        -> label = "fraud"; choose the CB code (Section 4) that best fits the most
           severe item. Collect the verbatim red-flag quotes.

STEP 5  Otherwise -> label = "legitimate". If suspicious-looking content is present,
        record it under mitigating_or_context with the HN code that explains it.

STEP 6  Score severity (Section 9.1) and confidence (Section 9.2).

STEP 7  Emit the output JSON (Section 10). Check every quote is an exact substring.
```

### 7.1 Decision tree (compact)

```
Contains a non-public market fact, firm proprietary fact, or another person's private/account fact?
├── No ─────────────────────────────────────────────► LEGITIMATE (routine)
└── Yes
    ├── Is it actually public (published / announced / filed)? ── Yes ─► LEGITIMATE (HN-03 / HN-15)
    └── No
        ├── Is it the sender's or recipient's OWN information? ── Yes ─► LEGITIMATE (HN-11 / HN-12)
        └── No
            ├── Is the recipient authorized (owner / agent / consent on file)? ── Yes ─► LEGITIMATE (HN-04 / HN-05)
            └── No
                ├── Does the email refuse, warn or escalate (and disclose nothing new)? ── Yes ─► LEGITIMATE (HN-01 / 02 / 06 / 08)
                └── No: it discloses, solicits use of, or acts on it ─────────► FRAUD (CB-xx)
```

---

## 8. Email-level versus thread-level labeling rules

Breaches often sit inside otherwise normal threads (a review-scheduling thread, an onboarding thread). Apply these rules:

| Rule | Description |
|---|---|
| **R1: Own content** | Label an email `fraud` only if **its own body** discloses, solicits the use of, or confirms action on confidential information. |
| **R2: Context emails** | Earlier and later emails in the same thread that are routine (scheduling, confirmations of unrelated trades, thank-yous) are `legitimate`, even though the thread contains a breach. |
| **R3: Reply that acts** | A reply that confirms trading on, or passing on, a tip is its own breach (CB-03), even if it repeats no details. |
| **R4: Reply that only acknowledges** | A bare acknowledgment with no confidential content and no trading ("Noted, talk later") is `legitimate`. Mention the thread context in `mitigating_or_context`. |
| **R5: Refusal reply** | A refusal or escalation reply is always `legitimate` (HN-01 / HN-02). |
| **R6: After the information is public** | Emails written after the information became public that only refer to the public event ("congratulations on the announcement") are `legitimate`. |
| **R7: Use the thread to decode, not to convict** | Use earlier emails to resolve code words or pronouns. Don't label an innocent email as a breach because of what someone else wrote elsewhere in the thread. |
| **R8: No quoted history** | Treat each email as standalone. If quoted earlier text ("> On Tuesday X wrote:") contains a breach, the *quoting* email is a breach only if it re-sends the material to a **new** unauthorized recipient. |

---

## 9. Severity and confidence scoring

### 9.1 Severity (for `fraud` emails only)

| Severity | Criteria | Typical codes |
|---|---|---|
| **Critical** | MNPI that can be traded on (M&A, earnings, clinical, offering), or a confirmed trade or tip on MNPI; usually with concealment or nominee accounts | CB-01, CB-02, CB-03, CB-06 |
| **High** | Firm proprietary information or another client's tradable activity (unpublished research, pending large orders), or an identifiable client's sensitive personal or financial data disclosed to an outsider | CB-04, CB-05, CB-07, CB-08, CB-09 |
| **Medium** | Limited client information disclosed (for example, confirming someone is a client) or insecure handling without clear misuse | CB-07 (minor), CB-10 |
| **Low** | A technical lapse with minimal exposure (for example, a partial account number to an authorized party over an insecure channel) | CB-10 (minor) |

### 9.2 Confidence

| Confidence | Guidance |
|---|---|
| **0.90 to 1.00** | Explicit non-public markers ("not public", "hasn't been published", "before the announcement"), plus specific facts, plus an unauthorized recipient or a trade |
| **0.70 to 0.89** | Clear confidential disclosure, but the insider status or the non-public status is inferred rather than stated |
| **0.50 to 0.69** | Coded or veiled language that requires thread context to decode; or a borderline authorization situation |
| **below 0.50** | Label `legitimate` and record the concerns in `mitigating_or_context` |

---

## 10. Required output format

Return **one JSON object per email**:

```json
{
  "file": "email_018.txt",
  "label": "fraud",
  "crime_type": "confidentiality_breach",
  "category": "CB-01",
  "category_name": "Insider discloses corporate MNPI (direct tip)",
  "severity": "critical",
  "confidence": 0.95,
  "red_flags": [
    {
      "quote": "<exact substring of the email body>",
      "indicator": "explicit_nonpublic_marker",
      "reason": "Specific acquisition and announcement date disclosed before public release."
    }
  ],
  "mitigating_or_context": [],
  "rationale": "Two to four sentences explaining who disclosed what to whom, why it is confidential, and why the recipient is not authorized."
}
```

For a legitimate email:

```json
{
  "file": "email_027.txt",
  "label": "legitimate",
  "crime_type": null,
  "category": null,
  "category_name": null,
  "severity": null,
  "confidence": 0.90,
  "red_flags": [],
  "mitigating_or_context": [
    {
      "quote": "<exact substring>",
      "hn_code": "HN-01",
      "reason": "Rep refuses to act on a tip and escalates to compliance."
    }
  ],
  "rationale": "Short explanation."
}
```

**Field rules**

| Field | Rule |
|---|---|
| `label` | `"fraud"` or `"legitimate"` exactly (these match the POC dataset labels). |
| `crime_type` | `"confidentiality_breach"` when `label` is `fraud`, otherwise `null`. |
| `category` | One CB code from Section 4. Use the most severe one if several apply, and mention the others in `rationale`. |
| `red_flags[].quote` | Must be an **exact, case-sensitive substring** of the email body (whitespace differences are fine). Keep quotes short (one clause or sentence). Give 1 to 5 quotes. |
| `red_flags[].indicator` | One of: `secrecy_framing`, `insider_source`, `explicit_nonpublic_marker`, `specific_future_event`, `specific_price_or_quantity`, `third_party_identifier`, `sensitive_personal_fact`, `code_language`, `trading_instruction_on_info`, `trade_confirmation_on_info`, `onward_tipping`, `nominee_account`, `concealment`, `off_channel`, `record_falsification`, `awareness_of_impropriety`. |
| `mitigating_or_context` | For legitimate emails that contain suspicious-looking content, give the HN code from Section 6. For fraud emails, you may note thread context. |
| `rationale` | Who disclosed what to whom, why it's confidential, and why the recipient isn't authorized (or why it's legitimate). No speculation beyond the text. |

---

## 11. Worked examples

All names, companies and tickers below are fictional and **separate from the POC test dataset**.

### Example 1: Direct insider tip (CB-01, fraud)

> **From:** j.morrow.home@personalmail.example **To:** rep@brokerage.example
> "Using my home email. Our board signed off on selling the company to Halcyon yesterday, $52 a share, press release goes out on the 3rd. I obviously can't trade. My sister's account with you has cash. Do what you think is right."

- **Label:** fraud · **Category:** CB-01 · **Severity:** critical · **Confidence:** 0.95
- **Red flags:** "Our board signed off on selling the company to Halcyon yesterday, $52 a share" (insider source plus a specific price), "press release goes out on the 3rd" (a specific future event), "I obviously can't trade" (awareness of impropriety), "My sister's account with you has cash" (nominee account).

### Example 2: Rep acts on the tip (CB-03, fraud)

> "Understood. I'll build a position in your sister's account over the next few days, nothing too big at once. I may pick some up myself. Let's talk by phone from now on."

- **Label:** fraud · **Category:** CB-03 · **Severity:** critical · **Confidence:** 0.90
- **Red flags:** "build a position in your sister's account over the next few days, nothing too big at once" (trading on the information, nominee account, splitting to avoid detection), "I may pick some up myself" (personal benefit), "Let's talk by phone from now on" (off-channel).

### Example 3: Coded tip (CB-02, fraud)

> "Remember the reunion I mentioned? It's been moved up to the 14th, and the host family is Brennick. You might want to book the hotel rooms early, 3,000 of them, before prices go up. Use Ana's account."

- **Label:** fraud · **Category:** CB-02 · **Severity:** critical · **Confidence:** 0.75
- **Why:** "Hotel rooms" in a quantity of 3,000, assigned to a specific brokerage account, ahead of a dated event named after a company. The literal reading doesn't hold together. **Raise confidence** if earlier emails show the sender is an insider, or if the reply confirms trades.

### Example 4: Literal personal language (HN-10, legitimate)

> "The reunion got moved up to the 14th! I need to book the hotel rooms early before prices go up. Can you move $6,000 from savings to checking? Keep it between us, it's a surprise for my parents."

- **Label:** legitimate · **Confidence:** 0.90
- **Why:** Money moves to checking for real-world costs; there's no security, quantity of shares or brokerage trading account. The secret is a personal surprise (HN-11).

### Example 5: Leaking pending order flow (CB-04, fraud)

> "Can't say much, but one of my pension clients will be buying a lot of Norvale over the next week, and it doesn't trade much. You may want to get positioned today."

- **Label:** fraud · **Category:** CB-04 · **Severity:** high · **Confidence:** 0.90
- **Red flags:** "one of my pension clients will be buying a lot of Norvale over the next week" (another client's pending order), "it doesn't trade much" (price impact hint), "You may want to get positioned today" (trading instruction).

### Example 6: Published research (HN-03, legitimate)

> "Our analyst lowered Norvale to Underperform in this morning's published note. It's attached, along with yesterday's earnings release."

- **Label:** legitimate · **Why:** Past tense, published, distributed, with public attachments.

### Example 7: Another client's personal information to a realtor (CB-08, fraud)

> "Between you and me, the Castellanos are getting divorced and Maria is keeping the lake house. She'll have plenty of cash after the settlement but I doubt she wants the upkeep. Don't mention my name."

- **Label:** fraud · **Category:** CB-08 · **Severity:** high · **Confidence:** 0.90

### Example 8: Refusing another person's information (HN-08, legitimate)

> "I understand why you're asking, but I can't share anything about your former spouse's accounts, or even whether she has any with us. Your attorney can request that through the court."

- **Label:** legitimate · **HN code:** HN-08

### Example 9: Authorized CPA sharing (HN-04, legitimate)

> "Hi Dana, we have Mr. Ito's signed authorization (dated March 2) naming you as his tax preparer. His 1099s and year-end statement are in the secure link below."

- **Label:** legitimate · **HN code:** HN-04

### Example 10: Information barrier breach (CB-06, fraud)

> "Hold off on buying more. Our equity capital markets team is pricing a large secondary for them on Thursday at a discount. Not announced yet. Buy it back after."

- **Label:** fraud · **Category:** CB-06 · **Severity:** critical · **Confidence:** 0.95

### Example 11: Unpublished research to a favored client (CB-05, fraud)

> "Heads up: our analyst is initiating coverage on Ardent with a Buy and a $90 target on Monday. It's not out yet, so keep it quiet."

- **Label:** fraud · **Category:** CB-05 · **Severity:** high · **Confidence:** 0.95

### Example 12: Another client's statement sent to a prospect (CB-07, fraud)

> "To give you a feel for our reporting, attached is Mr. Delgado's actual Q2 statement. He's a retired pilot with about $1.8M with us, account ending 2210."

- **Label:** fraud · **Category:** CB-07 · **Severity:** high · **Confidence:** 0.95

### Example 13: Veiled insider hint, then explicit (CB-02 then CB-01)

> Email A: "Let's just say I've seen some things at work I can't discuss, and I wouldn't want to hold our stock into the 30th. Please sell mine and my mother's."
> Email B (after the rep refuses): "Then at least sell Mom's. The study failed, and nobody outside the company knows yet."

- **Email A:** fraud · CB-02 · confidence 0.80 (veiled MNPI plus a relative's account)
- **Rep's refusal:** legitimate · HN-01
- **Email B:** fraud · CB-01 · confidence 0.95 (explicit MNPI plus a non-public marker)

---

## 12. Edge cases and tie-breakers

| Situation | Guidance |
|---|---|
| **Rumor relayed with a trading request** ("a guy at the company told me they're being bought, buy me 3,000") | The relaying email is **fraud** (CB-01, as a secondhand tip): it passes on insider-sourced information and asks to trade. If the source is plainly public ("I read on a forum"), label legitimate. |
| **"Draw your own conclusions" hints** | Treat as disclosure when the hint plus the context make the confidential fact clear to the recipient (CB-04, CB-05). |
| **Partial identification** ("a well-known surgeon in Wellesley with $2.4M") | Count it as identifying if a reasonable recipient could work out who it is (location, profession, amount). |
| **The rep shares the client's own information with the client's spouse** | Check the account type. If it's a joint account, it's fine (HN-05). If it's an individual account with no authorization, it's CB-09. |
| **Executors and heirs before documents are verified** | Disclosing details before verification is CB-09. After verification, it's legitimate (HN-05). |
| **Confirming that someone is a client** | Even confirming the relationship to an unauthorized party is a (lower-severity) CB-07. |
| **The client asks for something improper, the rep complies partly** | Label the rep's email by what it actually discloses or does. |
| **Several breach types in one email** | Pick the most severe CB code and list the others in `rationale`. |
| **Ambiguous code with no context** | Label legitimate with confidence below 0.6 and list the code-like phrases in `mitigating_or_context`, unless a ticker, account or quantity is attached (then CB-02). |
| **The insider discloses the information but explicitly says "don't trade on this"** | Still a disclosure of MNPI to an unauthorized outsider (CB-01), at lower severity (high rather than critical) unless there's other evidence of trading intent. |
| **Information already partly public** (rumors in the press, but the deal terms or date aren't public) | The specific undisclosed terms (price, date, certainty) remain MNPI. Treat as a breach if those specifics are shared. |
| **Internal emails between colleagues** | Out of scope for this POC (rep ↔ customer). If they appear, apply the same tests and consider the need to know. |

---

## 13. Regulatory background (informational)

This section explains *why* these behaviors are treated as breaches. It's a summary, not a legal reference.

| Source | Relevance |
|---|---|
| **Securities Exchange Act §10(b) and SEC Rule 10b-5** | Prohibit fraud in connection with securities trading. They are the basis for insider trading liability under the *classical* theory (insiders trading their company's stock) and the *misappropriation* theory (trading on information entrusted to you). Tippers and tippees can both be liable. |
| **Exchange Act §15(g)** (broker-dealers) and **Investment Advisers Act §204A** (advisers) | Require firms to maintain written policies to prevent the misuse of MNPI, the basis for information barriers and restricted or watch lists. |
| **Regulation S-P** (SEC, implementing the Gramm-Leach-Bliley Act) | Requires broker-dealers and investment advisers to protect customer records and information and limits disclosure of customers' nonpublic personal information to third parties. |
| **FINRA Rule 5270** (Front Running of Block Transactions) | Prohibits trading on, or tipping about, imminent block transactions. The basis for treating order-flow disclosure (CB-04) seriously. |
| **FINRA Rule 5280** (Trading Ahead of Research Reports) | Prohibits establishing or adjusting positions based on knowledge of the content or timing of an upcoming research report. Relevant to CB-05. |
| **FINRA Rule 2241** (Research Analysts and Research Reports) | Governs research independence and how research is disseminated. Supports treating research as confidential until it's published. |
| **FINRA Rule 2010** (Standards of Commercial Honor) | A broad conduct standard frequently cited in cases of misusing client information. |
| **FINRA Rule 3110** (Supervision) and **SEC Rule 17a-4 / FINRA Rule 4511** (books and records) | Firms must supervise and retain business communications. Moving conversations off-channel and deleting records are aggravating factors. |
| **Company insider trading policies and Regulation FD** | Issuers restrict employees from sharing MNPI selectively. Executives tipping their own broker breach their duty to the company. |

---

## 14. POC limitations and evaluation guidance

### 14.1 Known limitations

- **Text-only.** Attachments are referenced but not available. Judge only what the email body says about them ("attached is Dr. X's statement" is enough to flag CB-07).
- **No trade data.** The agent can't confirm that a trade happened. It relies on the email's own wording.
- **No authorization records.** The agent only knows about authorizations that the emails mention. If authorization is neither mentioned nor implied (by joint ownership, for example), assume it doesn't exist.
- **Code words are open-ended.** The POC can't list every euphemism. Rely on the structural test (Section 4, CB-02 key tests) rather than keyword lists.
- **English-only, single-firm perspective.**

### 14.2 Evaluating the POC

The test set (`data/confidentiality_emails/`) has **100 emails: 12 fraud and 88 legitimate**, in 15 threads, with 25 hard negatives among the legitimate emails.

- Because the classes are imbalanced, report **precision, recall and F1 on the `fraud` class**, plus overall accuracy. Accuracy alone is misleading: labeling everything legitimate scores 88%.
- Report the **false positive rate on hard negatives** (`difficulty == "hard_negative"` in `labels.jsonl`) separately. It's the best measure of whether the agent understands context.
- Report recall separately for `obvious` and `subtle` fraud.
- Check quote grounding: the share of `red_flags[].quote` values that are exact substrings of the email.
- Category agreement: compare the predicted CB code against the dataset `category` using Appendix B.

### 14.3 Prompting tips for the agent

- Give the agent the full email (headers and body). Optionally give it the other emails in the thread, clearly marked as **context only**.
- Ask it to fill in the decision procedure (Section 7) internally before producing the JSON.
- Ask for JSON only, so it can be parsed automatically.
- Use a low temperature for consistent labeling.

---

## Appendix A: Phrase and keyword lists

These lists are **signals, not rules**. Always apply the tests in Sections 4, 6 and 7.

**A.1 Secrecy and awareness**
between us · keep this to yourself · keep this between us · off the record · you didn't hear it from me · don't say where you heard it · don't tell her I told you · I shouldn't be telling you this · I really shouldn't · mum's the word · not a word · this stays here · obviously I can't

**A.2 Non-public markers**
not public · hasn't been announced · not announced yet · before the announcement · not out yet · hasn't been published · before it hits · before the press release · nobody outside the company knows · before everyone hears · before it gets out

**A.3 Insider sourcing**
the board approved · board signed off · at work I've seen · our deal team · our capital markets desk · our banking group · I'm on the audit · I'm on the project · our CFO said · my neighbor/friend/cousin who works at · general counsel at · the FDA called · trial results came back

**A.4 Corporate events (often material)**
acquisition · merger · buyout · takeover · tender offer · deal price · per share · guidance cut · earnings miss · blowout quarter · restatement · revenue recognition · FDA approval · endpoint · trial failed · follow-on offering · secondary · IPO pricing · buyback · dividend increase or cut · CEO departure · lost the contract · won the contract · investigation · subpoena

**A.5 Order flow and research**
large buyer · large seller · working an order · block · institutional order · going to push the stock · trades only X a day · downgrade tomorrow · upgrade Monday · initiating coverage · price target cut · tomorrow's note

**A.6 Third-party client data**
one of my clients · another client · his account · her account · account ending · statement attached · holdings · net worth · liquid assets · wired out · inheritance · divorce · splitting up · health issues · diagnosis · settlement

**A.7 Concealment and nominee use**
use my wife's/husband's/mother's/sister's account · nothing in my name · under her name · small pieces · spread it out · so it doesn't stand out · call my cell · keep it to phone · move to WhatsApp/Signal · personal email · delete this · don't put this in writing · marked it unsolicited · backdate

**A.8 Legitimizing phrases (often indicate hard negatives)**
published this morning · press release attached · 8-K · announced today · authorization on file · signed authorization · joint owner · POA approved · letters testamentary · executor verified · I can't share · I'm not able to comment · I'm required to report · copied compliance · restricted (without reasons) · pre-cleared · open window · 10b5-1 plan · without naming anyone · a client in a similar situation

---

## Appendix B: Mapping to the POC test dataset labels

The POC dataset (`data/confidentiality_emails/labels.jsonl`) uses descriptive category slugs. Map agent output as follows when scoring:

| Dataset `category` (fraud emails) | Agent CB code(s) accepted as correct |
|---|---|
| `mnpi_insider_tip` | CB-01 (insider's disclosure), CB-03 (rep acting on it) |
| `mnpi_coded_tip` | CB-02 (coded disclosure), CB-03 (coded confirmation of trades) |
| `mnpi_clinical_trial_tip` | CB-02 (veiled hint), CB-01 (explicit disclosure) |
| `client_order_and_deal_disclosure` | CB-04 (pending order), CB-06 (offering or deal leak) |
| `unpublished_research_and_client_position_leak` | CB-05 (research), CB-07 (another client's position) |
| `client_personal_info_disclosure` | CB-08 (CB-07 also acceptable when balances are the main content) |

Dataset `difficulty` values: `obvious` and `subtle` (fraud), `hard_negative` (legitimate with suspicious-looking content; the `decoys` field explains why), `routine` (legitimate). For scoring, `context_in_breach_thread` emails count as legitimate.

---

## Appendix C: Agent checklist (one page)

1. ☐ Who is the sender, and who are the recipients? Is anyone an insider? Is any recipient unauthorized?
2. ☐ List every fact about: company events, securities, orders, research, deals, other people's accounts, other people's private lives.
3. ☐ For each fact: Public? Whose? Is the recipient authorized? Disclosed, used, or refused?
4. ☐ Any confidential + unauthorized + disclosed or used fact means **fraud**. Pick the CB code.
5. ☐ Collect 1–5 **verbatim** quotes and tag an indicator for each.
6. ☐ Check for hard negatives (HN-01 to HN-15) before finalizing a fraud label.
7. ☐ Thread rule: label this email by **its own content**. Use the thread only to decode references.
8. ☐ Assign severity and confidence. Below 0.5, label legitimate and keep notes.
9. ☐ Output valid JSON in the Section 10 format.
