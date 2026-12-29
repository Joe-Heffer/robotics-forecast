# Plan: observations, metrics and forecasts for self-driving laboratories

Status: proposal, 29 December 2026. Nine of the forecasts are logged as F21 to F29. Nothing has been added to `data/`.

This plan covers issues [#22](https://github.com/Joe-Heffer/robotics-forecast/issues/22) (dataset), [#24](https://github.com/Joe-Heffer/robotics-forecast/issues/24) (forecasts) and the laboratory part of [#33](https://github.com/Joe-Heffer/robotics-forecast/issues/33) (near-term questions). The full dataset and any laboratory model stay deferred until the V1 decision in [#32](https://github.com/Joe-Heffer/robotics-forecast/issues/32). Forecasts and a small set of anchor observations can go ahead now, because they need no model and forecasts only become useful once time has passed.

## Scope

A **self-driving laboratory (SDL)** here is a physical laboratory where software chooses the next experiment from earlier results, machines carry it out, and the loop runs at least twice. In the [two-dimensional autonomy scale](https://pmc.ncbi.nlm.nih.gov/articles/PMC12368842/) this means multiple closed-loop cycles in software and at least an automated workflow (level 2) in hardware.

* **Included:** chemistry, materials, batteries and wet-lab biology, in any country.
* **Recorded separately:** automated laboratories where people choose the experiments. Many commercial sales are of this kind, or do not say.
* **Excluded:** simulation-only studies and high-throughput screening with no feedback.

## Metrics

The three North Star metrics in the [vision](README.md#2-self-driving-laboratories-autonomous-science) need tighter definitions before anyone collects data. The proposed changes are below.

### 1. Unattended operation

The vision treats “unattended campaign horizon” and “Lab MTBI” as one metric. They should be split, because a longest run is a best case and a mean is an average.

| Metric | Definition | Unit |
|---|---|---|
| **Lab `MTBI`** | Operating hours / unplanned human interventions, as in [V1](causal-model.md#definitions) | hours |
| **Longest unattended run** | Longest demonstrated closed-loop run with no human touch, planned or unplanned | hours |
| **Longest assisted run** | As above, but planned restocking is allowed | hours |
| **Planned touches** | Human visits for reagents, consumables, samples or waste | per operating day |

V1 leaves planned work out of `MTBI`. In laboratories, restocking may be what limits a run, so it needs its own count. The assisted and unassisted split follows [Volk and Abolhasani (2024)](https://pmc.ncbi.nlm.nih.gov/articles/PMC10866889/). Their example is a reactor with a demonstrated unassisted lifetime of two days, set by a precursor that degrades, and an assisted lifetime of up to one month.

Where a source reports no interventions in *T* hours, record `MTBI` > *T* / 3 (95% confidence, constant rate), the V1 rule.

### 2. Cost and time per validated experiment

| Metric | Definition | Unit |
|---|---|---|
| **Cost per validated experiment** | (Labour + equipment depreciation + consumables + maintenance + facility) / validated experiments | 2026 US$ |
| **Loop time** | From choosing an experiment to updating the planner with its result, split into plan, prepare, characterise and update | hours |
| **Binding stage** | The stage with the lowest throughput | category |

Record throughput as well as loop time. Parallel plates give high throughput with a long loop.

“Validated” needs levels, because sources mean different things by it:

| Level | Test |
|---|---|
| E0 | The run finished |
| E1 | The result passed a stated quality check |
| E2 | Replicated in the same laboratory |
| E3 | Reproduced by an independent group |

Report the count at each level. Use E1 for throughput and cost, since E3 will be rare. The proposed headline measure of quality is the **survival rate**, the share of claims that hold up when re-examined.

### 3. Leverage

**Validated experiments per week per researcher** = E1 experiments per week / full-time-equivalent staff, counting operators, engineers and remote monitors as well as scientists. Leaving out support staff would overstate the gain.

### Supporting indicators

| Indicator | Why it matters | Source |
|---|---|---|
| Acceleration factor against a stated baseline | Fewer experiments for the same goal. Multiplies with throughput. | Papers and reviews |
| Autonomous laboratories sold, installed and in use, as three counts | Orders come well before use | Company filings, customer statements |
| Instruments per installation | Size of deployment | As above |
| Capital raised and public funding awarded | Leads capacity; can reverse | Company and agency announcements |
| Share of SDL papers reporting interventions, cost and a baseline | Shows whether the metrics above can be measured at all | Annual sample of papers |
| Products on sale whose composition came from an SDL | The final outcome | Company statements |

## Observations

### Anchors found so far

These are candidates for `data/`. “Checked” means the figure was read in the linked source.

| System | Observation | Metric | Status | Caveat |
|---|---|---|---|---|
| Liverpool mobile robot, 2020 | [688 experiments over eight days](https://strathprints.strath.ac.uk/74759/), about 86 a day; robot working [172 of 192 hours](https://news.liverpool.ac.uk/2020/07/08/experiment-too-big-hire-a-mobile-robot-scientist/), or 90% | Run length, throughput | Checked | Human touches not established, so neither run type can be assigned yet |
| A-Lab, 2023, corrected January 2026 | [36 of 40 reported successes confirmed](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12872444/) on re-analysis, 4 inconclusive: a survival rate of 90% | Survival rate | Checked | Re-analysis was by the authors, with peer review. The correction also says the materials were new to the platform, not necessarily to science. |
| A-Lab, as above | [36 of 57 targets](https://pmc.ncbi.nlm.nih.gov/articles/PMC10700133/) made, in a 17-day run | Run length, success rate | Search summary only | Read the paper before entry |
| OpenAI and Ginkgo, 2026 | [480 plates and 29,527 unique reaction compositions in six months](https://cdn.openai.com/pdf/5a12a3bc-96b7-4e07-9386-db6ee5bb2ed9/using-a-gpt-5-driven-autonomous-lab-to-optimize-the-cost-and-titer-of-cell-free-protein-synthesis.pdf), about 1,100 a week over six rounds | Throughput | Checked | Company preprint. People prepared, loaded and unloaded reagents. No staff hours given, so leverage cannot be calculated. |
| Colour-mixing testbed, 2026 | [Six runs of about four hours, no manual intervention](https://arxiv.org/abs/2611.11690) | Lab `MTBI` > 8 hours | Checked; bound is derived | Preprint. A simple dye task. |
| Literature review, 2025 | [Median acceleration factor of 6](https://arxiv.org/abs/2508.06642), with a wide range | Acceleration factor | Checked in abstract | Only studies that reported a baseline |
| Ginkgo Nebula, November 2026 | [More than 100 automation carts](https://finance.yahoo.com/healthcare/articles/ginkgo-bioworks-reports-third-quarter-210500915.html) in one laboratory | Installation size | Checked | Company claim |
| PNNL M2PC | [More than 100 instruments, opening in 2029](https://www.pnnl.gov/news-media/pnnl-breaks-ground-first-its-kind-autonomous-laboratory-biosciences) | Planned capacity | Checked | A plan, so not an observation of use |
| Amazon and Lila, December 2026 | [Commitment of up to $100 million](https://www.lila.ai/news/amazon-taps-lilas-autonomous-labs-for-nine-of-its-hardest-problems) | Demand | Checked | A ceiling, not spending |

### Gaps

I found no usable baseline for these, after a limited search:

* Cost per experiment. The OpenAI and Ginkgo paper gives the cost of the protein made ($422 per gram), which is a different quantity.
* Validated experiments per researcher.
* Lab `MTBI` from a count of interventions, as opposed to a bound from a run without any.
* A worldwide count of SDLs.

### Collection rules

1. Put SDL records in a new file, `data/sdl_observations.csv`. The existing file holds one number per series and period, which does not fit records of individual systems.
2. Columns: `system, organisation, country, field, period, metric, value, unit, bound, validation_level, hardware_level, software_level, status, evidence_type, note, source`.
    * `bound` is `exact`, `lower` or `upper`.
    * `status` is `measured`, `estimated` or `guess`.
    * `evidence_type` is `peer_reviewed`, `preprint`, `company` or `independent`.
3. Record missing values as “not reported”. The reporting share is a metric.
4. Keep corrections and retractions as new rows, linked to the original.
5. Do not fit a trend through record runs. They differ in task and are chosen for being good.

Start with about 15 systems: the anchors above, then others chosen for spread across fields and countries. The current list is mostly from the US and UK, and Chinese laboratories are the most obvious omission.

## Forecasts

Nine of these 12 questions are in the [log](../forecasts/predictions.csv), under the F numbers shown. The log takes precedence if the wording differs. S05, S07 and S08 are drafts. The probabilities are judgement, set by Claude on 29 December 2026, with no model and no track record.

Rules for all questions:

* “By” a date includes that date. Each row allows time after the event for reports to appear.
* If the named source stops publishing, use a statement by another party to the event, then a report by Reuters, Bloomberg, *Nature* or *Science*.
* If there is still no public evidence by the resolution date, the answer is no.

### Near term (event by the end of 2027)

| ID | Question | Probability | Resolves by | Source | Basis |
|---|---|---|---|---|---|
| S01 (F21) | Google DeepMind states that its automated materials laboratory in the UK is running experiments, by 31 December 2027 | 0.78 | 2028-03-31 | Google DeepMind | [Planned for 2026](https://deepmind.google/blog/strengthening-our-partnership-with-the-uk-government-to-support-prosperity-and-security-in-the-ai-era/). I found no report that it has opened. |
| S02 (F22) | Ginkgo or Novo states that the autonomous laboratory sold to Novo is in use at Waltham, by 31 December 2027 | 0.50 | 2028-03-31 | Ginkgo filings and releases | Sale announced in 2026. Delay and silence are both plausible. |
| S03 (F23) | Ginkgo announces the sale of an autonomous laboratory to a second drug maker with annual revenue above $10 billion, by 31 December 2027 | 0.50 | 2028-03-31 | Ginkgo filings and releases | One such sale so far |
| S04 (F24) | Lila Sciences announces a closed funding round of $1 billion or more, by 31 December 2027 | 0.50 | 2028-01-31 | Lila | Talks were reported in June 2026, with no announced close found |
| S05 | A paper or preprint first posted in 2027 reports a closed-loop physical campaign of 168 hours or more with no human touch, including restocking | 0.15 | 2028-03-31 | The paper, which must state this | Two of the longest runs above do not establish it |

### Medium term (event in 2028 to 2030)

| ID | Question | Probability | Resolves by | Source | Basis |
|---|---|---|---|---|---|
| S06 (F25) | As S05, for papers first posted from 2027 to 2029 | 0.45 | 2030-03-31 | As S05 | More systems and more time |
| S07 | A paper first posted from 2027 to 2028 reports both the number of unplanned interventions and the operating hours for an SDL run for 1,000 hours or more | 0.30 | 2029-03-31 | The paper | Tests whether Lab `MTBI` becomes measurable |
| S08 | A paper first posted from 2027 to 2028 reports SDL cost per experiment with labour, equipment and consumables shown separately | 0.55 | 2029-03-31 | The paper | Tests whether cost becomes measurable |
| S09 (F26) | A named laboratory customer outside the maker’s group confirms that it pays for a humanoid that handles samples or runs instruments, by 31 December 2028 | 0.40 | 2029-03-31 | The customer | No such case found. Uses the V1 definition of a humanoid, which includes wheeled ones. |
| S10 (F27) | PNNL states that M2PC is open to outside users, by 31 December 2029 | 0.45 | 2030-03-31 | PNNL | Planned for 2029. Large building projects often run late. |
| S11 (F28) | Lila Sciences or Periodic Labs enters insolvency, closes, or is sold for less than it raised, by 31 December 2029 | 0.17 | 2030-03-31 | Company or court records | Well funded, with little public evidence of revenue |

### Long term

| ID | Question | Probability | Resolves by | Source | Basis |
|---|---|---|---|---|---|
| S12 (F29) | A company sells a product and states that an SDL first identified its composition, by 31 December 2031 | 0.45 | 2032-03-31 | The seller | No such product found. Moving from discovery to production is slow, but the test counts niche products such as reagents. |

Related questions must not be counted as independent evidence of skill:

* **Capital:** S04 and S11
* **Ginkgo sales and delivery:** S02, S03 and S10
* **Unattended running:** S05 and S06. S05 implies S06, so its probability must never be higher.
* **Reporting:** S07 and S08

S05, S06, S07 and S08 can only be settled as “no” by a search. The method for F25 (S06) is in [`forecasts/questions.csv`](../forecasts/questions.csv). S05 can use it with a 2027 end date. S07 and S08 need their own search terms before they are logged.

## Order of work

| Step | Work | When |
|---|---|---|
| 1 | Agree the definitions above, then update the vision document | Now |
| 2 | Fix search terms for S07 and S08, then log S05, S07 and S08. The other nine are logged. | Next, under #33 |
| 3 | Enter the checked anchors, with the new file and a test for its columns | Now, if a small exception to the #22 deferral is acceptable |
| 4 | Extend to about 15 systems and sample 50 recent papers for the reporting share | After #32 |
| 5 | Calculate which of the four stages sets throughput (#23) | After step 4 |
| 6 | Add model-based forecasts of the three North Star metrics | Only if step 4 finds enough data |

The prediction log cannot be edited after merging. Give each question’s resolution source and rules in `forecasts/questions.csv`, as described in the [log guide](../forecasts/README.md).
