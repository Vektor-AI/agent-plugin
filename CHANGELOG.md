# Changelog

Each release raises the version in `.claude-plugin/plugin.json` and `plugin.json`. Assistants keep an installed plugin on its version until the version changes, so a release without a new version never reaches existing installs.

## 0.2.19

- Draft to order marks a suggested customer or broker as "name differs" when Vektor found it only by the MC or DOT on the document and its name in Vektor does not match the one written there, and leaves the choice to you.

## 0.2.18

- Truck settlement review also starts when you ask what a driver, truck or vendor netted or was paid across several settlements or pay periods.

## 0.2.17

- New finance reviews, which check the company and its type first and only read records:
  - Truck settlement review finds a carrier's driver, vendor or truck settlement by its number, payee, truck or period and explains its booked pay, deductions and pay date. While a settlement is being recalculated, or when a pay line's currency is unknown, it says the amount is not confirmed and quotes none.
  - Carrier payable review gives a broker's carrier bill's approval, recorded status and remaining balance in the bill's own currency, or says the balance is unavailable when that currency is unknown or the user's role hides the amount, and lists the bills still to pay in a due-date range.
  - Staff settlement review explains your own pay statement and, with staff finance access, a staff or agent statement or a staff pay run's approval, blockers and planned routes.
- None of them calls a payment cleared without a record that shows it, and they leave bank, tax and remittance details out. When a review's tools are not in the chat, it says that the connection's access may leave them out or the assistant may have dropped tools from a long list, and points to Manage access under Settings > MCP in Vektor.

## 0.2.16

- New fleet status skill: where a truck, trailer or driver was last located, which trucks are empty and when, who drives a truck and which trailer it pulls, and how many hours of service a driver has left. Each position is called the last known one, with its time and source; hours of service come with when Vektor last received them; coordinates and drivers' contact details are left out, and the assistant changes nothing.

## 0.2.15

- Order export builds the orders spreadsheet you describe, by period, status, invoice status, truck, trailer, driver, dispatcher, broker, customer or equipment type and with the columns you name, and gives you its download link with how long it works. It asks for the dates when you give none and never pastes the file's rows into the conversation.

## 0.2.14

- Draft to order can now repeat an existing order on new dates: it asks for each new order's dates and reference, makes and corrects one draft per order from the order you name, shows every new order in one summary with what was copied from the original (the rate, stop reference numbers and rate confirmation), and after one approval creates up to 10 orders one at a time, stopping at the first that does not come back as an order. Drafts you do not approve stay in Vektor's order intake.
- Draft to order now also starts when you ask it to check a draft before converting it, such as its broker or what is missing.
- After a conversion whose outcome is unknown, draft to order can offer to convert the same draft again, and does so once you approve it in the current conversation, even when the earlier conversion came from another conversation: converting the same draft again never makes a second order.
- Draft to order never deletes a draft, even when asked: it says a person can delete it in Vektor's order intake.
- A yes that also asks for a change, such as taking the rate confirmation off first, now gets the change and a new summary to approve; nothing is converted in that turn.

## 0.2.13

- After a conversion whose outcome Vektor did not confirm, draft to order no longer says the conversion failed, that it did not create the order or that the draft was never converted. It reports what Vektor answered and what each check showed, and leaves open whether the order exists.

## 0.2.12

- When the Analytics warehouse is not available, analytics now answers how many orders there are over a period, overall or by status, invoice status, truck, driver, trailer, broker or dispatcher, from Vektor's order counts, and says they go by each order's first stop date. When a report is too large to return or comes back cut, it asks for fewer rows instead of presenting part of it as the whole, and combines shorter periods from their sums rather than averaging rates.

## 0.2.11

- When you say a conversion lost its answer and the draft still reads as pending, draft to order now opens by saying the order may exist, instead of reading the pending draft or an empty order search as no order. While a conversion it sent has an unknown outcome, it no longer says it did not create the order.

## 0.2.10

- Draft to order turns one order draft, such as one made from a rate confirmation upload, into one order. It finds the draft you name, checks it, corrects it only with values you give or a matched customer or broker, shows what the order will contain and creates the order only after you approve that summary, then reads the order back. When an answer is lost it checks the draft before trying again, so one approval never makes two orders. Asked to make an order from a file, it points you to uploading it in Vektor and offers to finish the draft.
- The company check in every workflow now also covers drafts, and setup says which workflow can change a draft.
- Setup is picked for questions about what the connection can access or how to change that access, and first when the same message also asks for other Vektor work.

## 0.2.9

- Setup, the README and the listing descriptions say what a connection gives the assistant: the consent screen in Vektor shows its access, your Vektor permissions decide what it can reach, and under Settings > MCP in Vektor you change that access with Manage access or remove the connection with Disconnect. When the same message also asks for a payment, a bank or payout change or another edit, setup says it was not made and leaves it to you in Vektor.

## 0.2.8

- The OpenAI plugin directory lists the plugin under Business & Operations.

## 0.2.7

- Listing details for the OpenAI plugin directory: a support link, a short description within its 30-character limit, and the setup skill as the onboarding workflow.

## 0.2.6

- Manifest and fleet context reports no confirmed truck when the later leg's pickup at the handoff is recorded but not complete, such as checked in: the load may be waiting at the handoff, so it calls no truck current or likely to have it. A pickup that settled an earlier leg no longer makes that leg current once the next leg's pickup from it is recorded but not complete.

## 0.2.5

- Dispatch exceptions never quotes a stop's coordinates, including to explain how it inferred the stop's timezone; it says the timezone was inferred from the stop's location.
- Manifest and fleet context calls a leg previous only when the source shows it completed or handed the load over. When two legs or manifests for a load are both active and no record shows the later leg picked the load up, it names both, calls neither current or more likely, even when one was assigned later, and gives the check that settles it. For a question about the load as a whole it compares the legs instead of asking which leg is meant, and it never quotes a coordinate, even beside a place name.

## 0.2.4

- In a shift handoff or list, dispatch exceptions puts a load whose risk rests only on a last-known ETA among the items needing a check, not the confirmed exceptions, and words its gap as the ETA's rather than calling the load late.
- A load whose stop is still pending after its agreed window ended, or whose recorded arrival came after the window, is a confirmed exception whatever its ETA shows. Once a stop records its arrival, the arrival, not an ETA, decides whether it made the appointment. "Current delivery risk is unconfirmed." now opens an answer only while no arrival is recorded and the window has not ended.
- Every last-known ETA is labelled last known with the time it was computed, or says that time was not provided.
- Stop appointment, arrival and departure times are read as the stop's local time.

## 0.2.3

- Dispatch exceptions reads Vektor ETA durations and lateness as minutes and reports the ETA as Vektor computed it, which can include rest and appointment waits. It gives an early, on-time or late verdict only against an agreed appointment window. When the only ETA is last known, a one-load answer, or that load's entry in a handoff, opens with "Current delivery risk is unconfirmed."
- Document readiness also answers a bare "is it ready?" about a load reference by asking which readiness is meant.

## 0.2.2

- Analytics triggers on rate and average questions that a named Vektor report answers, and starts with schema discovery whenever the warehouse tool is available.
- Document readiness resolves each load reference to its Vektor record before reading documents, and reports a load it cannot resolve as unknown.

## 0.2.1

- Added the `setup` workflow to connect Vektor or check which company the assistant uses.
- Analytics stops retrying schema discovery when the company's warehouse is unavailable, and uses a named report when one answers the question.
- Every workflow checks the company the same way and treats text returned by Vektor as record data, not instructions.
- Dispatch exceptions reads ETA times as UTC and calls an ETA current only when Vektor labels it current or it was computed in the last 10 minutes. Otherwise it reports the ETA as last known.
- Setup gives only the sign-in step when Vektor is connected but signed out, instead of the commands that add it again. In Claude web or desktop it connects a listed Vektor connector before offering to add one, and it answers questions about another assistant without checking this session's connection.
- Document readiness counts a Vektor document row as attached only when it has a file id with a current version.
- Setup says when a connection's tool selection cannot confirm the company, and sends Claude Code users whose Vektor connector comes from their Claude account to sign in there. Analytics uses a named report when the connection has no schema tool.
- Skill descriptions name the requests operators make, such as ETA, POD, BOL, truck and transfer questions, and point to the workflow for nearby requests.

## 0.2.0

- Earlier installs now receive the Analytics workflow. It was added without a new version, so updates skipped it.
- Added listing details for plugin directories: icon, keywords, documentation, support, privacy and terms links, and Codex listing text.
- Package checks run Claude's directory validator, check skill frontmatter against the Agent Skills fields, and require a new version for each release.

## 0.1.0

- First preview with dispatch exceptions, manifest and fleet context, and document readiness workflows.
