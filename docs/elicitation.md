# Expert elicitation plan

**No elicitation has been run, and no range has changed because of this page.** It needs people with relevant knowledge and a facilitator. This page chooses the inputs and drafts the questions for part 3 of issue #56.

The method follows [SHELF](https://shelf.sites.sheffield.ac.uk/): experts first judge alone, then discuss their differences, and then agree what an impartial observer would believe.

## Inputs

These rank highest in the [open unknowns](open-unknowns.md) among inputs that the data cannot settle. `annual_log_sd` ranks fifth but is left out, because it describes yearly noise that is better estimated from shipment data.

| Input | Current range | Why data cannot settle it |
|---|---|---|
| `mtbi_2026` | 0.5 to 8 hours | [Four usable sites](pooled-mtbi.md), none of them a customer’s |
| `mtbi_annual_growth` | 1.2 to 2.4 times a year | No system has been measured twice |
| `other_use_growth` | 0.05, 0.45, 0.85 (log growth) | No forecast separates these uses |
| `monitoring_half_mtbi` | 0.3 to 5 hours | No published figures for robots per supervisor |
| `mtbi_ceiling` | 30 to 5,000 hours | No mobile robot has reached a plateau |

## Draft questions

Each asks about something that could be observed. Ask for the lowest and highest plausible values first, then the median, then the quartiles.

1. **`mtbi_2026`:** Take all humanoids doing paid tote handling in December 2026. Over one week, how many operating hours pass for each unplanned human intervention?
2. **`mtbi_annual_growth`:** The same count is made a year later, on the same work, with that year’s robots and software, and with no change in the number deployed. By what factor have the hours per intervention risen?
3. **`other_use_growth`:** If prices and funding stay level, how many humanoids will ship in 2027 for uses outside factories and warehouses, for each one shipped in 2026?
4. **`monitoring_half_mtbi`:** At what number of hours between interventions would a site manager let one person watch two robots?
5. **`mtbi_ceiling`:** Take a mobile robot design that has been in service for ten years. How many operating hours would pass between interventions in tote handling?

Convert the answer to question 3 to a natural logarithm before using it.

## Steps

1. Recruit four to eight people. Include site operators and integrators as well as developers. Record each person’s interests.
2. Send an evidence summary: the pages linked above, with their weaknesses.
3. Practise on a question with a known answer.
4. Collect each person’s judgements before any discussion.
5. Discuss, agree one distribution for each question, and record the reasons and any dissent.
6. Publish the questions, all judgements and the reasoning here. Name people only if they agree.
7. Update the ranges in a pull request that reports the effect on results. The status stays `guess`, or `estimated` where evidence supports it.

Do not use answers from a language model in place of experts’ judgements.
