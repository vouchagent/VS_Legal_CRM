# Demo script: Vouchstone LegalCRM for a law firm

An 18-minute live demo (9 minutes in its short form) for a managing partner, intake manager or firm administrator.
One story runs through it: **an inquiry arrives at 9:02 and is a signed client with an open matter by 9:15, with nobody retyping anything.**

Every step marked ✔ was run end to end on the demo site. Steps marked ◻ exist in the product but need a check on your own site before you show them.

## The message to land

Say this in the first minute, and again at the end:

> "Most firms lose clients between the first call and the signed letter. Inquiries sit, conflict checks live in someone's head, and the engagement letter goes out three days later. This closes that gap. Every inquiry is screened, checked for conflicts, and moved to a signed engagement from one screen, and you approve everything a client sees."

Three proof points to keep returning to:

1. **Speed.** Inquiry to signed engagement in minutes.
2. **Safety.** A conflict check on every lead and deal, with a recorded sign-off.
3. **Control.** Claude drafts and summarises; a person approves anything that reaches a client.

## Before the demo (10 minutes)

| Check | How |
| --- | --- |
| Demo data is loaded | Lead inbox shows about 10 inquiries, Pipeline shows deals with values |
| Email really sends | Settings → Email sending shows the mailbox connected and sending on |
| Claude is on | Lead inbox cards show a "Claude's read" block |
| Your test mailbox is open in another tab | Use `you@yourfirm.example` (your own test mailbox) for the live lead; never a demo address |
| My day rail is open | Button at the top right, left of New intake |
| Browser at 100% zoom, light theme, bookmarks bar hidden | |
| One practice run of steps 2 to 6 | It creates a lead, deal and matter; that is fine |

Do not send anything to the seeded demo people. Their addresses end in `example.com` and will bounce.

## The script

Each step has the same parts: **Goal** (why this step exists), **Click path** (exactly what to do), **What appears** (so you know it worked), **Say** (the talk track), **Land the point** (the one sentence to slow down for), **If it goes wrong**, and **Likely question**.

Read the talk track aloud twice before the first demo, then put it in your own words. Do not narrate clicks ("now I click here"); talk about the firm's problem while your hands do the work.

---

### 1. Open on the problem (1 min) ✔

**Goal:** make them recognise their own Monday morning before they see any feature.

**Click path**

1. Have **Lead inbox** already open (sidebar → Intake → Lead inbox). Do not start on a login screen.
2. Scroll the list slowly once, top to bottom, then back up.

**What appears**

- Four counters across the top: **Open inquiries**, **Waiting for a call back**, **Conflict checks to review**, **Open matters**.
- Two tabs: **For review** (with a count) and **Ignored**.
- One card per inquiry: name, email and phone, a score with a Hot / Warm / Cold tag, a **Remove…** menu and an **Accept** button.
- At the bottom of each card: practice area, state, source ("via Google Ads") and how long ago it arrived with a red **call now**.

**Say**

> "This is Monday at nine. These came in since Friday evening: the website form, Google Ads, a couple of referrals, one missed call. Every firm I talk to has the same two questions at this point. Which of these do I call first? And is any of them someone we cannot act for?"
>
> "Look at the red timers. Your target is a call back in fifteen minutes. This one has been waiting two hours. That is usually the client who signs with whoever answered first."

**Land the point:** "The first firm to respond usually gets the client. This screen exists so that is you."

**If it goes wrong:** if the list is empty, the **For review** tab is filtered: clear the search box at the top right. If there are too many cards, the pager at the bottom shows ten at a time.

**Likely question:** *"Where do these come from?"* → The public intake form, the booking page, tracked phone numbers, and connected systems. Each card shows its source.

---

### 2. Screening: Claude reads every inquiry (2 min) ✔

**Goal:** show that triage is already done before a person opens the inbox, and that the AI stays in its lane.

**Click path**

1. Stay on the **Helena Brandt** card. Do not click into it yet.
2. Move the pointer along the **Screened** strip, then down to the **Claude's read** box.
3. Optional live moment: scroll to **Devon Ellis** and click **Screen with Claude** (or **Read again** if it has a read already). Wait three to eight seconds.

**What appears**

- **Screened** strip with three chips: **Case type match**, **Location match**, **No conflict**. A chip turns amber when the answer is not known ("Location not given").
- Her message in plain text: rear-ended by a delivery truck, two surgeries, off work, insurer has made an offer.
- **Claude's read**, in four lines:
  - a red **High urgency** pill with the reason (pending settlement offer, she asked for a call today);
  - **Next:** the one action to take;
  - **Ask for:** the facts that are missing (offer amount, the insurer's deadline, whether she has signed anything, whether she has other counsel);
  - **Names for the conflict check:** the other parties it found in her message.

**Say**

> "Nobody on your team has touched this yet. Three things are already answered: is this a kind of case we take, is it somewhere we practice, and is there a conflict."
>
> "Then this box. Claude has read what she wrote and it is telling your intake person three things. First, this is urgent, and here is why: an insurer has made her an offer and she wants advice before she answers. Second, here is what to ask her on the call. Third, here are the names to run for conflicts, including the trucking company she mentioned in passing."
>
> "A new intake coordinator with this in front of them makes the call a ten-year paralegal would make."

**Land the point:** pause, then: "Notice what it did *not* do. It did not reply to her. It did not tell her whether to take the offer. It prepared your person for the call. Nothing an AI writes reaches a client unless someone at your firm approves it."

**If it goes wrong:** if **Screen with Claude** shows an error, say "that one needs the connection" and move on; Helena's read is already saved and makes the point. Do not retry on stage.

**Likely questions**

- *"Is it always right?"* → No, and it does not need to be. It is a briefing for a person, not a decision. The chips come from your own practice areas and states; the read is a summary of the client's own words.
- *"Can we turn it off?"* → Yes, one switch in Settings. The inbox, scoring and conflict checks work without it.

---

### 3. A new inquiry and an automatic conflict check (3 min) ✔

**Goal:** the strongest moment in the demo. A conflict is caught without anyone asking for a check, and the decision is recorded.

**Click path**

1. Click **New intake** (top right, or press `N`).
2. Fill the form:

   | Field | Enter |
   | --- | --- |
   | First name / Last name | A made-up person, e.g. Jordan Avery |
   | Email | `you@yourfirm.example` (your own test mailbox) |
   | Phone | `+1 415 555 0190` |
   | Practice area | Personal Injury |
   | How did they reach you? | Referral |
   | Other parties involved | `Coastline Freight LLC` |

3. Read the grey line under the form aloud: "A conflict check runs automatically when you save."
4. Click **Create lead**. You land on the new lead's page.
5. Point at the header, then the **Conflict check** panel, then the **Lead score** panel.
6. Click **Review and sign off**.
7. In the **Decision** column choose **Not a conflict** for every hit.
8. Type a note, e.g. `Same adverse party on two unrelated accidents. No shared client.`
9. Click **Clear**.
10. Click the lead number next to "For" at the top to go back.

**What appears**

- On the lead: an orange **Possible Conflict** tag, the stage path stopped on **Conflict check**, and the **Qualify and create deal** button greyed out.
- In the Conflict check panel: "Searched 2 names · … possible hits · highest severity Medium" and one line per hit, e.g. **Coastline Freight LLC matches Coastline Freight LLC (Adverse party · lead)**. Expect one hit per earlier demo run that used the same company, so the count grows each time you rehearse.
- On the review page: a table (Searched, Matched, Role, Match, Severity, Decision) and a **Sign-off** panel with **Clear**, **Waived**, **Conflict — decline**, and a place to upload a signed waiver. **Clear** stays disabled, with "1 hit still to review", until every hit has a decision.
- After clearing: a green **Clear** tag, "Signed off by … · date and time", and the lead score rises because the conflict penalty is gone.

**Say**

While typing: 
> "A referral calls. Your receptionist takes a name, a number, and who the other side is. That is all."

After Create lead:
> "I did not ask for a conflict check. It ran when I saved. And it found something: Coastline Freight is already the other side in a different inquiry that came in this week."
>
> "Look at what the system did about it. The engagement button is switched off. Nobody can send this person a fee agreement until a human has looked."

On the review page:
> "This is the part your malpractice carrier cares about. Every possible conflict gets a decision. I cannot clear this check until I have marked each one. If it is a real conflict I decline here. If the client consents, I upload the signed waiver here and it stays attached."

After Clear:
> "Now it is on the record: who cleared it, when, and the reason. Two years from now, if anyone asks how you screened this client, you open this page."

Back on the lead, point at **Why this score**:
> "And this number is not a black box. Phone and email on file, matches a practice area, came by referral. It is a priority for intake, not a decision about taking the matter."

**Land the point:** "In most firms this is found three weeks in, after work has started. Here it is found in the first thirty seconds, and the system will not let the engagement go out until someone signs off."

**If it goes wrong**

- No hit appears: you mistyped the company name. Click **Edit**, fix **Other parties**, then **Run again** in the Conflict check panel.
- **Clear** is disabled: a hit still says "Not reviewed". Set its decision first.

**Likely questions**

- *"What does it match against?"* → Clients, adverse parties and related parties on every lead, deal, matter and contact, including records synced from your practice-management system. Names are normalised, so "Coastline Freight, L.L.C." still matches.
- *"Too many false positives?"* → The match threshold is a firm setting. Exact matches are flagged higher than near matches.
- *"Who can sign off?"* → Whoever you give the role to. The sign-off is locked afterwards.

---

### 4. First response in one click (2 min) ✔

**Goal:** show a good first reply going out from the firm's own mailbox in under a minute, and prove it is real by showing it arrive.

**Click path**

1. On the lead, click **Email** in the header. A **New email** panel opens with the client's address filled in.
2. Type a subject: `Your inquiry with Vouchstone Law`.
3. Click **Draft with Claude**.
4. In "What should Claude write?" type: `thank them for the referral and ask for the date of the accident`. Click **Draft**.
5. When the text appears, click **Warmer** or **Shorter** once to show it can be adjusted, then **Close**.
6. Change one word by hand in the message.
7. Click **Send email**.
8. Switch to your mailbox tab and open the message.
9. Switch back and scroll to **Activity**.

**What appears**

- The Claude panel offers three ready prompts (Confirm we received their inquiry, Ask for missing details, Follow up politely) and, after a draft, **Shorter**, **Warmer**, **More formal**, **Fix grammar**, **Rewrite** and **Undo**.
- Under the buttons: "A draft for you to edit. Nothing is sent until you send it."
- In **Activity**: a blue-dotted **Email** entry with the time, who sent it, and **Show all** to expand the text.

**Say**

> "Your intake person does not write this from scratch and does not paste a template. They say what they want in plain words."
>
> "Read it. It thanks them, it asks one clear question, it offers a call. It does not say 'you have a strong case'. It is written to stay on the right side of giving advice."
>
> "And it is still theirs. I can make it warmer, shorter, or just change a word." (change the word) "Now I send it."

In the mailbox:
> "That is a real email, from your firm's address, in the client's inbox. Not a system notification from a no-reply address."

Back on Activity:
> "And the record knows it happened. Whoever picks this up tomorrow sees the whole history."

**Land the point:** "Inquiry to a personal reply in under a minute, and a person approved every word."

**If it goes wrong:** if the email has not arrived after fifteen seconds, do not wait. Say "that will land in a moment", show the **Activity** entry instead, and check the mailbox again at step 5.

**Likely question:** *"Can it send automatically?"* → Follow-up sequences can send timed emails you wrote in advance (see Workflows). Anything Claude writes waits for approval.

---

### 5. Accept, engage, sign (4 min) ✔

**Goal:** the payoff. From accepted inquiry to signed letter to open matter, with the audience watching each state change.

**Click path**

1. Sidebar → **Lead inbox**. Your new lead is at the top. Click **Accept**.
2. You land on the deal page. Point at the stage path.
3. In **Engagement letter**, click **Create letter**.
4. Check **Signer** and **Signer email** are filled in, and that **Send for signature** is not greyed out with "Clear the conflict check before sending". If it is, see *If it goes wrong* below. Leave **Send with** on "Built-in signing (email link)".
5. Set **Fee arrangement** to Hourly. In **Fee details** type `$350/hour, $2,500 retainer`.
6. Click **Save and re-render**. Scroll the letter preview so they can read the Fees section.
7. Click **Send for signature**.
8. Switch to the mailbox tab. Open the new email and click the signing link.
9. On the signing page: scroll the letter, tick the agreement box, check the name field (it is already filled in with the signer's name; do not type it again), click **Sign document**.
10. Switch back to the deal and refresh the page.
11. Click **Open matter**.

**What appears**

- Deal page header with a green **Clear** tag carried over from the lead.
- Stage path: **Qualification → Consultation scheduled → Conflict check → Engagement sent → Engaged**, with the current stage highlighted.
- The letter: date, "Dear …", **Scope of representation**, **Fees** (with your fee text), **Conflicts of interest**, and a signature block.
- After sending: the letter status changes to **Sent** with the time, and the form becomes a read-only summary.
- Signing page: "Engagement letter from Vouchstone Law", the letter, **Open as PDF**, the consent checkbox, "Type your full name to sign", and two buttons: **Sign document** and **I do not want to sign**.
- After signing and refresh: letter **Signed**, stage path on **Engaged** with ticks on the earlier stages, an **Open matter** button in the header, and a matter number under **Connected records**.

**Say**

On Accept:
> "We have decided to take this. One click. The inquiry becomes a prospective engagement, and the conflict sign-off came with it. I am not doing that work twice."

On the letter:
> "This is your engagement letter, from your template, with this client and this matter already in it. I set the fees." (type) "And it rewrites itself."
>
> "No one opened Word. No one saved a PDF to a desktop called 'final v3'."

On the signing page, turn slightly toward the audience:
> "Now be the client for a moment. This is on their phone. There is no account to create and no app to download. They read it, they tick the box, they type their name." (do it) "Done. And they can decline from here too, which you would also want to know straight away."

After refresh, point at each in turn and stop talking for a second between them:
> "Signed. … Engaged. … And a matter is open."
>
> "I did not open that matter. Signing did. The client, the practice area, the responsible attorney and the parties are already on it."

**Land the point:** "From the first call to a signed client is where firms lose people. That was four minutes, and nobody retyped anything."

**If it goes wrong**

- **Accept** is greyed out: the conflict check is still open. Hover to show "Clear the conflict check first", and use it: "this is the safeguard working".
- **Send for signature** complains about an open conflict: same answer. Sign off the check from the deal's Conflict check panel.
- The signing email is slow: on the deal, click **Check status** to show it is sent, and keep talking; open the link when it lands.
- Deal still shows **Sent** after signing: refresh once more. The matter opens a moment after the signature.

**Likely questions**

- *"We use Docusign."* → **Send with** lists any signing service you have connected. Built-in signing is there so you can start without one.
- *"Is typed-name signing valid?"* → It records consent to sign electronically, the typed name, the time, and keeps the signed copy. Whether that suffices for a given document in your jurisdiction is a call for the firm.
- *"Can we use our own letter?"* → Yes. Templates are yours, with fields for client, matter and fees.

---

### 6. The matter, and the working day (2 min) ✔

**Goal:** show that the work continues in the same place, and that time capture is effortless.

**Click path**

1. On the matter page, move down the left column, then the right.
2. Click **Start timer** in the header. Keep talking for ten seconds.
3. Stop it from the running-timer pill in the top bar.
4. Open the **My day** rail (button left of **New intake**) if it is closed.
5. Collapse and expand one section of the rail.

**What appears**

- Header: "Client name - Practice area" with tags for status, client, area and attorney.
- Left: **Documents**, **Court dockets** (with **Watch a docket**), **Client portal** (with **Invite client**, a reply box and **Draft with Claude**).
- Right: **Payments** (with **Request a payment**), **Deadlines** (with **Add**), **Parties**, **Systems**.
- The rail: **Timers**, **Upcoming** (deadlines, tasks, consultations by day) and **Recent** records.

**Say**

> "The matter already knows who the client is and who the other side is, because intake captured it once."
>
> "Time." (click Start timer) "I start it where I am working. I do not go to another screen and search for the matter." (keep talking, then stop it) "That is a time entry on this matter. Lawyers lose billable time in the gap between doing the work and writing it down; this removes the gap."
>
> "And on the right is my day: what is running, what is due, and where I was a minute ago."

**Land the point:** "Intake does not hand over a sticky note. It hands over a matter that is already set up."

**Likely question:** *"Is this replacing our practice-management system?"* → No. It covers first contact through engagement, then keeps the matter in step with the system you already use.

---

### 7. The partner's view (2 min) ✔

**Goal:** turn to the person who signs the cheque. Money and accountability.

**Click path**

1. Sidebar → **Pipeline**.
2. Point at the three tabs: **Intake**, **Hired**, **Not hired**, then the amount "in view" at the top right.
3. Point at one column header and its **sum** pill.
4. Drag one card from **Consultation scheduled** to **Conflict check**.
5. Click **Hired**, then back to **Intake**.
6. Sidebar → **Reports**. Leave the period on **90 days**.

**What appears**

- Pipeline: one coloured column per stage with a count and a total; cards showing practice area, priority, deal amount, conflict status and owner. A toast confirms the move.
- Reports: six tiles (Inquiry to engaged, Win rate, Speed to lead, Consult show rate, Conflict turnaround, Open matters), each with its definition underneath; an **Intake funnel**; and **Inquiries by source** with inquiries, engaged clients and fees per source.

**Say**

On Pipeline:
> "This is for the partners' meeting. Every prospective engagement, what it is worth, and where it is stuck. That column is engagement letters that went out and have not come back. That is revenue waiting on a signature."

On Reports:
> "Three numbers matter here. **Speed to lead**: how long before someone responds. **Inquiry to engaged**: of everyone who contacts you, how many become clients. And this table: which sources bring fees, and which only bring phone calls."
>
> "If you spend money on advertising, this is the first time you can see what it returned in signed clients, not clicks."

**Land the point:** "You are already paying for these inquiries. This shows you what happens to them."

**If it goes wrong:** if a drag does not take, drop the card onto the column body, not the header. If a tile says there is no data for the period, switch to **12 months**.

**Likely question:** *"How is win rate calculated?"* → Each tile states its definition under the number. Read it out.

---

### 8. The assistant that works overnight (1 min) ✔

**Goal:** finish the product tour on leverage: work that happens when nobody is there, still under the firm's control.

**Click path**

1. Sidebar → **Agent desk**.
2. Point at the counters, then the filter chips: **All**, **Follow up**, **Review**, **Reply**.
3. Find a **Review** card about a filing deadline and read its second line.
4. On a **Reply** card click **Review draft**, show the composer, then **Collapse**. Do not approve.
5. Optional: under **Ask Claude**, click **Which inquiries has nobody answered?**

**What appears**

- "Waiting for your decision" and "Recently approved or applied" counts.
- Cards with a one-line reason and two buttons: **Mark done** / **Dismiss**, or for replies **Approve and send** / **Dismiss**.
- A deadline card that cites the rule it used and ends with "General rule; an attorney must confirm."
- **Team workload** and **Recent activity** on the right.

**Say**

> "While the office is closed, this keeps working. It sorts new inquiries, drafts the first reply, and notices things: this inquiry has had no response in nine hours; this one may be close to a filing deadline."
>
> "Read this card. It names the rule it relied on, and it says an attorney must confirm. It is flagging, not deciding."
>
> "And nothing has left the building. Every one of these is waiting for a person. Approve, edit, or dismiss."

**Land the point:** "It does the noticing. Your people do the deciding."

**If it goes wrong:** never click **Approve and send** on a seeded card. Those people are fictional and the email would bounce.

**Likely question:** *"What if it drafts something wrong?"* → Then it is dismissed and nothing happened. That is why approval is not optional.

---

### 9. Close (1 min)

**Goal:** restate the story in their terms, then stop talking.

**Click path:** go back to the matter you opened in step 5 and leave it on screen.

**Say**

> "Twelve minutes ago this person did not exist in your system. They have now been screened, checked for conflicts with a signed record, sent a personal reply, engaged on your letter, and they have an open matter with time recorded on it."
>
> "Your team typed a name, a phone number, and one sentence."

Then ask, and wait for the answer:

> **"Where does this break down in your firm today: the first call back, the conflict check, or getting the letter signed?"**

Whatever they say, go back to that screen and show it again slowly. That is the part they will buy.

**Next step to offer:** a two-week trial on their own intake form with their own engagement letter template, measured on one number: speed to lead.

---

### Timing at a glance

| Step | Minutes | Running total |
| --- | --- | --- |
| 1. The problem | 1 | 1 |
| 2. Screening | 2 | 3 |
| 3. Conflict check | 3 | 6 |
| 4. First response | 2 | 8 |
| 5. Accept, engage, sign | 4 | 12 |
| 6. Matter and working day | 2 | 14 |
| 7. Partner's view | 2 | 16 |
| 8. Agent desk | 1 | 17 |
| 9. Close | 1 | 18 |

Short on time? Do 1, 3, 5 and 9. That is the whole argument in nine minutes.

### Who is in the room

| Audience | Spend longer on | Skip or shorten |
| --- | --- | --- |
| Managing partner | 3 (risk), 7 (money), 9 | 6 |
| Intake manager or receptionist | 1, 2, 4 | 7 |
| Firm administrator or operations | 5, 6, 8 | 2 |
| Risk or ethics partner | 3, and the sign-off record | 4, 6 |

## If you have more time

| Topic | Where | Status |
| --- | --- | --- |
| Follow-up sequences that stop when the client replies or signs | Workflows | ✔ page and editor; ◻ a scheduled email arriving on its own |
| All client texts and calls in one list | Conversations | ✔ with demo threads; ◻ live texting needs Twilio |
| Contacts with roles (client, adverse party, expert) | Contacts | ✔ viewing; ◻ saving a new contact |
| Retainer and fee requests with a pay link | Lead or matter → Payments | ◻ card payments need Stripe |
| Connections to Clio, MyCase, Filevine, Docusign, Box and others | Connectors | ◻ none connected on the demo site |
| Dark theme | Moon icon, top left | ◻ |

## Do not demo yet

- **Voice intake agent.** It has never taken a live call. It needs a LiveKit project and an ElevenLabs key.
- **Texting and missed-call text-back.** Needs a Twilio account.
- **Card payments.** Needs Stripe keys.
- **Sync with a practice-management system.** No connector has been tested against a real account.

If asked, say what is true: "That is built and not yet connected on this site. I would rather show it to you working than describe it."

## Questions you will get

| Question | Answer |
| --- | --- |
| Does the AI talk to our clients? | No. It drafts and summarises. A person approves anything that is sent. |
| Does it give legal advice? | No. Drafts are written to avoid it, and deadline notes say an attorney must confirm. |
| Where does client data go? | It stays in your CRM. Text is sent to Claude only when AI assist is on, and it can be turned off in Settings. |
| What if the conflict check misses a name? | It matches on normalised names with a threshold you set, across clients, adverse parties and contacts. It supports the lawyer's judgment; it does not replace it. |
| Can we restrict who sees a sensitive matter? | Yes. A matter can be walled so only listed people can open it. |
| Do we have to replace Clio / MyCase? | No. This handles intake through engagement and is designed to sit in front of them. |

## Reset after the demo

Each run leaves one lead, one deal, one matter and two emails in your mailbox. Remove the lead from the inbox with **Remove → Not a fit** if you want a clean list, or leave them: they make the pipeline and reports look lived in.
