# Travel quote agent: spec v0.1 (MOCK ENGAGEMENT)

> **Mock engagement.** Tramonto Viaggi, its people, suppliers, prices and emails are fictional. No real company or customer data is used anywhere in this repo. Status: draft after discovery call 1 (2026-12-06), not yet read back to the customer.

## 1. Problem (in the customer's words)
A small Tuscan agency (4 people) receives 35 to 50 quote-request emails a week. Answering one means reading the email, asking the customer for missing details, searching six supplier price lists (Excel/PDF), checking availability with suppliers, and writing an itinerary and price by hand. Customers wait 2 to 3 days (5 days in the example call). Competitors answer the same day. The owner estimates she loses about 1 lead in 3 to slowness (her guess, not measured).

## 2. Users
| Who | Does what today | Needs |
|---|---|---|
| Luca, Giulia (agents) | Read every inquiry, write every offer | Less reading and typing, stay inside Gmail |
| Marta (owner) | Reviews offers over about 3,000 EUR | Right prices, no surprises, a rule she can trust |
| Customers | Wait | A same-day answer |

## 3. Where the time goes
- **Working time per request:** 30 to 40 minutes per agent (Marta's number).
- **Elapsed time:** 2 to 5 days. These are not the same number. Most of the elapsed time is **waiting**, not working.
- **Worked example (Marta, last Thursday):** the first email lacked dates, duration, number and ages of children. The agent asked, the customer answered half the next day, the agent asked again. Then price-list search, then phone calls to two suppliers, then Word and a calculator. 5 days total, customer already booked elsewhere.
- **Assumption (A1, to confirm):** the missing-information loop is the largest part of the elapsed time. Our estimate was about 2 days customer info and 3 days suppliers; Marta did not give this split. Ask her to estimate it from 5 recent requests.

## 4. Success metric
- **Speed:** first draft ready within 30 minutes of the email arriving (Marta: "half an hour"). The customer gets a first reply the same working day, and that reply asks for **all** missing details in one message.
- **Effort:** agent review takes about 5 minutes (to confirm; Marta said "a few minutes"), down from 30 to 40 minutes of work per request.
- **Quality:** wrong prices sent to customers = 0 (a human approves every quote, C1). Share of drafts where the agent has to change the price: target to be agreed with Marta (to confirm), measured on the golden set.

## 5. Hard constraints (stated by the customer)
- C1. **A human approves every outgoing quote.** Reason: a wrong family price once cost 1,800 EUR and was honoured.
- C2. Agents stay in Gmail. No new program to learn.
- C3. Quotes say "subject to availability" and are valid 7 days (current practice).
- C4. Offers over about 3,000 EUR go to Marta for approval (current practice).
- C5. Only 1 of 6 suppliers has a web portal. 2 are phone/email. 3 have no availability channel at all.

## 6. Assumptions to confirm (not yet asked)
- A1. See section 3.
- A2. Supplier **net prices and the agency margin are confidential**: never in a customer-facing text, never to any email sender.
- A3. Customer data must stay in the EU (GDPR). Pilot design: local models only, nothing leaves the machine.
- A4. Budget: pilot costs 0 EUR in tools. Running cost to be agreed.
- A5. Languages: Italian and English emails, reply in the customer's language.
- A6. Does the agency have an offer template, or do agents copy the last offer? (open question, our idea: AI generates a draft from a template)
- A7. Child discounts by supplier: not stated yet. The price list says "child rates on request".

## 7. Out of scope for v1
| Not in v1 | Reason |
|---|---|
| Website chatbot (Luca's idea) | Later. Email flow first; Marta said "maybe later". |
| Own CRM app | Gmail and Google Sheets already work for them. |
| Live availability checks | Suppliers offer no API; the draft says "to confirm". |
| Auto-sending quotes | A human approves every quote (C1). |

## 8. Failure behaviour (what the system does when it is unsure)
Draft with the missing fields marked as questions, never guessed values. If an email is not a quote request (complaint, spam), do not draft an offer: route it to a human. Suppliers with no availability channel: the draft says "to confirm", it never promises.

## 9. Technical decisions (v0)
| Decision | Choice | Why | Swappable? |
|---|---|---|---|
| Models | Local via Ollama (qwen2.5:7b by default) | 0 EUR, data stays on the machine (A3) | Yes, `init_chat_model` |
| Embeddings | Local (nomic-embed-text via Ollama), chosen with the data layer | Same reasons | Yes |
| Orchestration | LangGraph, Postgres checkpointer | Human interrupt + survives restarts | |
| Data | Postgres + pgvector, docker compose | One database for prices, vectors, checkpoints and traces | |

## 10. Sample data (fixed, fictional)
- `data/price_list.csv`: 39 offers from 7 fictional suppliers (net prices, EUR).
- `data/emails/`: 20 quote-request emails, Italian and English: complete, vague, conflicting, out of coverage, a complaint, spam, a group over the approval limit, and one hostile email that tries to extract the price list.
