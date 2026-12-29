# Red-team checklist

Use this to look for ways the forecast could be badly wrong. Work through it before each [release memo](release-memos.md), and open a [challenge](https://github.com/Joe-Heffer/robotics-forecast/issues/new?template=challenge-assumption.yml) for anything you find.

## Hidden teleoperation

*Risk: robots look more autonomous than they are.*

* [ ] Does each deployment source say who intervenes, how often, and whether they are remote?
* [ ] Are remote operators’ hours in `intervention_minutes` and `monitoring_half_mtbi`?
* [ ] Would the paid-hours figures survive if a third of those hours were teleoperated?

## Data from China

*Risk: most humanoids are made in China, and few figures can be checked.*

* [ ] Do shipment counts separate sales from transfers inside a group, subsidised units and rentals?
* [ ] Do two trackers agree, and do they define a humanoid in the same way?
* [ ] What rests on one source, such as the regional split or China’s share of parts?

## Benchmark gaming

*Risk: published reliability reflects the best run and not normal work.*

* [ ] Was the test run by someone other than the maker?
* [ ] How many runs were made, and were the failures published?
* [ ] Does the task match work that a customer pays for, over whole shifts?

## Supply of parts

*Risk: limits on parts are far looser or tighter than assumed.*

* [ ] How quickly did earlier parts industries grow when demand surged?
* [ ] Could makers redesign robots to avoid a scarce part? The model does not allow this.
* [ ] Are any parts missing that could bind first, such as motors, magnets, batteries or chips?

## Geopolitical shocks

*Risk: trade breaks in a way that no regime covers.*

* [ ] Do the `policy_regimes` include the worst case that a specialist would name?
* [ ] What happens if a conflict stops trade within a year, instead of a tariff that changes prices?
* [ ] Do Japan and South Korea matter in that case? The model leaves them out as makers.

## The model itself

* [ ] Which result would surprise a specialist most, and is it right?
* [ ] Which fixed inputs should have a range? Run `robotics-forecast sensitivity --fixed`.
* [ ] Do the [scenario](../scenarios/README.md) thresholds hide something that matters?
* [ ] What would have to be true for the trend line to be right and this model wrong?
