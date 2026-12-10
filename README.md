# Vektor TMS for your assistant

Check whether a delivery is on track, find the equipment assigned to a manifest, see which delivered loads still need paperwork, ask for totals such as weekly deliveries, see where a truck was last located and how many hours its driver has left, export orders as a spreadsheet, turn an order draft into an order, repeat an existing order on new dates, and review truck settlements, carrier bills and staff pay. The Vektor plugin gives your assistant workflows for each task. It uses the connection and company access you authorize in Vektor TMS.

## Get started

You’ll need a Vektor TMS account with access to the company you want to work in. Add the plugin for the workflows and the Vektor connection for your records.

### Claude on the web or desktop

1. Open [Customize > Plugins](https://claude.ai/customize/plugins), select **Add > Add marketplace** and enter `Vektor-AI/agent-plugin`. Then add the **Vektor TMS** plugin, and turn on **Sync automatically** for the marketplace so new versions arrive on their own.
2. Open [Customize > Connectors](https://claude.ai/customize/connectors), select **Add > Add custom connector**, name it Vektor and enter `https://mcp.vektortms.com/mcp`. On a Team or Enterprise plan, an Owner adds the connector in **Organization settings > Connectors**.
3. Connect Vektor, sign in and choose your company.

Plugins you add here also load in Claude Code when you start a session signed in to the same account, and they update automatically there too.

### Claude Code

1. In Claude Code 2.1.275 or newer, follow the [Vektor connection guide](https://mcp.vektortms.com/) from the directory where you use Claude Code. If Vektor already appears in `/mcp`, you can reuse that connection.

2. Run this in Claude Code:

   ```text
   /plugin install vektor --marketplace Vektor-AI/agent-plugin
   ```

3. Confirm the marketplace source and choose where to install the plugin. Run `/reload-plugins` if prompted, then check `/mcp`. Sign in and choose your company.

4. Turn on updates: run `/plugin`, open **Marketplaces**, select `vektor-plugins` and enable auto-update. Claude Code then installs each new version within a few minutes of starting a session; run `/reload-plugins` when it reports an update.

To set this up for a team, add the marketplace with auto-update and the plugin to the project's `.claude/settings.json`, or to managed settings for the whole organization:

```json
{
  "extraKnownMarketplaces": {
    "vektor-plugins": {
      "source": { "source": "github", "repo": "Vektor-AI/agent-plugin" },
      "autoUpdate": true
    }
  },
  "enabledPlugins": { "vektor@vektor-plugins": true }
}
```

### Codex CLI

1. Install the skills:

   ```sh
   codex plugin marketplace add Vektor-AI/agent-plugin
   codex plugin add vektor@vektor-plugins
   ```

2. If you haven’t connected Vektor yet, add the remote server:

   ```sh
   codex mcp add vektor --url https://mcp.vektortms.com/mcp
   ```

3. Follow the sign-in prompt and choose your company. If the connection needs sign-in later, run `codex mcp login vektor`. Open a new Codex session to use the skills.

4. To update, run `codex plugin marketplace upgrade vektor-plugins` and open a new session.

### Other assistants

Use `https://mcp.vektortms.com/mcp` in assistants that support remote MCP and OAuth. This source preview’s install instructions cover Claude, Claude Code and Codex CLI. Host directories have their own publishing and installation steps.

## Data and permissions

- The plugin contains instructions only. It runs no code on your computer and collects no data.
- The workflows read Vektor records and stop before changing a record, sending a message or opening a file. The one exception, draft to order, can correct a draft with values you give or a matched customer or broker, and creates one order from it only after you approve what it will contain. Asked to repeat an existing order, it makes one draft per new order from that order and creates up to 10 orders after you approve them together. Order export builds the orders spreadsheet you describe and gives you its download link, which works for about two hours; the assistant does not open the file. Fleet status gives each truck's, trailer's or driver's last known place and a driver's hours of service as Vektor last received them, with their time and source, and leaves out coordinates and contact details. The finance reviews read settlements, carrier bills and staff pay statements, quote an amount only in the currency the record gives it, and leave bank, tax and remittance details out.
- You approve the connection inside one company. The consent screen in Vektor shows the access the connection gets, and your Vektor permissions decide which records and actions it can reach.
- Records the assistant reads become part of your conversation with that assistant.
- To change that access later, open **Settings > MCP** in Vektor in the company you chose at sign-in and select **Manage access** for the assistant under **Connected assistants**, shown while the connection is active. Select **Disconnect** there to remove the connection.

## Try a task

Ask in your own words. To pick a skill yourself, run a Claude Code command below or type `@` in Codex and search for its name.

| Ask your assistant | Claude Code command |
| --- | --- |
| How many orders did we deliver last full week? | `/vektor:analytics` |
| Is load DEMO-101 still on track for delivery? | `/vektor:dispatch-exceptions` |
| What truck is assigned to manifest DEMO-M301? | `/vektor:manifest-fleet-context` |
| Which loads delivered this week still need a POD? | `/vektor:document-readiness` |
| Export last week's delivered orders as a spreadsheet. | `/vektor:order-export` |
| Where is truck 104, and how many driving hours does its driver have left? | `/vektor:fleet-status` |
| Turn the draft for reference DEMO-4417 into an order. | `/vektor:draft-to-order` |
| Repeat order 1042 for Thursday with reference DEMO-5501. | `/vektor:draft-to-order` |
| Why is driver settlement DEMO-STL-301 still being recalculated? | `/vektor:truck-settlement-review` |
| Is carrier bill DEMO-AP-401 approved, and how much do we still owe on it? | `/vektor:carrier-payable-review` |
| Can you explain my own staff pay statement for last week? | `/vektor:staff-settlement-review` |
| What is blocking approval of the Office staff pay run? | `/vektor:staff-settlement-review` |
| What delivery exceptions should the next shift know about? | `/vektor:dispatch-exceptions` |
| Which Vektor company are you connected to? | `/vektor:setup` |

Replace the example IDs with references from your company. A typical answer includes the source records and what still needs checking. Apart from draft to order, which can make and correct drafts and creates orders only after you approve them, the workflows only read records and build the orders exports you ask for. Your Vektor permissions determine which records the assistant can see.

Truck settlement review is for carrier companies and carrier bill review for broker companies; a hybrid company can use both. Staff settlement review works in either: your own pay statement needs access to your own pay in Vektor, and another person's statement or a staff pay run needs staff finance access.

## Troubleshoot

- **Vektor is missing or signed out.** Check **Customize > Connectors** in Claude or `/mcp` in Claude Code and Codex CLI. Use the exact URL `https://mcp.vektortms.com/mcp` when connecting. You can also ask the assistant to check the Vektor connection.
- **The assistant asks about a company.** Check which company you selected at sign-in. Use the [connection guide](https://mcp.vektortms.com/) to authorize another company.
- **The assistant can’t find a load or document.** Check the reference, date range, and your permissions in Vektor.
- **You used an earlier preview.** Install `vektor` and replace any saved `/vektor-tms:…` commands with `/vektor:…`. You can reuse your Vektor connection.
- **A workflow from the [changelog](CHANGELOG.md) is missing.** In Claude, select **Check for updates** for the marketplace in **Customize > Plugins**. In Claude Code, run `claude plugin marketplace update vektor-plugins`, then `claude plugin update vektor@vektor-plugins`. In Codex CLI, run `codex plugin marketplace upgrade vektor-plugins`. Start a new session after updating.

## Share feedback

If a task took too many steps, a tool was missing, or an answer was hard to use, try this prompt:

> Draft feedback about this Vektor task. Include what I tried, what I expected, and what happened. Use synthetic examples and leave out customer, load, and account details. Show me the draft.

Review the draft and send it through [Vektor support](https://vektortms.com/contact). For a reproducible plugin issue with synthetic data, you can also use [GitHub Issues](https://github.com/Vektor-AI/agent-plugin/issues).

## Contribute

The skills are open source under [Apache-2.0](LICENSE). To improve a workflow, start with the [contribution guide](CONTRIBUTING.md). Report security findings through the [private reporting instructions](SECURITY.md).

Access to hosted Vektor TMS services is governed by the [Vektor TMS Terms](https://vektortms.com/terms).
