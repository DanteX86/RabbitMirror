# Fading interests: draft for review

This draft restores the question behind the suppression index: **what used to be a
regular part of my viewing and has faded or disappeared?** It also asks the reverse:
what is new, and what was only a burst?

## What changed

| | Old suppression index | `activity-change` | `fading-interests` (this draft) |
|---|---|---|---|
| Periods | Two halves with equal record counts, so the overall score was always about zero | Two equal, dated periods | Two equal, dated periods, in whole weeks |
| Compared by | Category, which the parser never filled in | Channel share | Channel, or topics you define |
| Shows counts and shares | No | Totals and shares | Both, for every topic |
| Tells a habit from a burst | No | No | Yes |
| Flags thin or incomplete data | No | Only when it cannot compare | Yes |
| Lists the videos | No | No | Yes, with `--records` |
| Claims a cause | "Suppression" | No | No |

The old formula is not restored, because its result did not depend on the history.
`activity-change` is unchanged.

## Two fictional viewers

Both viewers watch the same 16 Woodworking, 12 Guitar and 20 Home repair videos, and
identical News and Cooking. Only the dates differ.

| Topic | Viewer | Views per week, earlier \| recent | Finding |
|---|---|---|---|
| Woodworking | Weekly | 2 2 2 2 \| 2 2 2 2 | Continuing |
| Woodworking | Weekend | 16 0 0 0 \| 0 0 0 0 | Short burst earlier |
| Guitar | Weekly | 3 3 3 3 \| 0 0 0 0 | **Disappeared** |
| Guitar | Weekend | 0 0 12 0 \| 0 0 0 0 | Short burst earlier |
| Home repair | Weekly | 0 1 1 0 \| 5 4 4 5 | **New interest** |
| Home repair | Weekend | 0 1 1 0 \| 1 16 0 1 | **Recent burst** |

Guitar and Home repair are the harder cases. Guitar goes from 12 views to 0, and Home
repair from 2 to 18, for both viewers, so a before-and-after count cannot tell them
apart. The report for the weekend viewer says:

```text
RECENT BURST: Home repair
  Views per week, earlier | recent:  0 1 1 0 | 1 16 0 1
  Observed:  2 of 67 views (3%) earlier, 18 of 55 (33%) recently. Earlier views fell in 2 of 4 weeks. Recent views fell in 3 of 4 weeks, with 16 of 18 in the two days from Sat 14 Mar 2026.
  Reading:   This takes up more of your recent viewing, but most of it came within two days. That is too little to call it a habit.
  Or maybe:  It could be a one-off project, or the start of something that lasts.
```

To see both full reports, from the repository root:

```bash
python examples/fading_interests/make_histories.py fading_interests_demo
python -m rabbitmirror analyze fading-interests fading_interests_demo/weekly.html --topics fading_interests_demo/topics.json --records
python -m rabbitmirror analyze fading-interests fading_interests_demo/weekend.html --topics fading_interests_demo/topics.json --records
```

## The rules

These thresholds are judgement calls, not measured values. Each saved result
includes them.

- **Regular:** watched in at least three quarters of the earlier weeks.
- **Short burst:** at least three quarters of the earlier views fall within two
  days in a row, and the views outside those two days are not regular on their own.
  If they are regular, the habit is judged without the burst, so a binge does not
  hide it.
- **Disappeared:** regular before, with no recent views.
- **Faded:** regular before, with both the count and the share now at half or less.
  Requiring both avoids calling a topic faded because you watched less of
  everything, or more of something else.
- **Regular before, uneven now:** regular before and not faded by the rule above, but
  the recent views, if there are at least four, fall in fewer than three quarters of
  the weeks or are mostly one burst.
- **New interest:** not regular before, regular now, with both the earlier count and
  share at half or less of the recent ones. An earlier burst is left out, because it
  was not a habit. With four or more views from before both periods, it is
  **returned** instead.
- **Recent burst:** not regular before, at least doubled in count and share, and at
  least three quarters of the recent views fall within two days in a row.
- **More than before, not regular:** at least doubled, but neither regular nor a burst.
- **Too few views:** fewer than four in both periods. The report gives their total
  instead of listing each one, unless `--records` is used.
- **Tentative:** either period has fewer than 20 views in total.

Topics come from a file you write that maps channels to topics. Without one, each
channel is its own topic. Views that cannot be assigned are listed as unclassified
and still count towards each period's total.

## Where it might be wrong

- **The period length matters.** With `--weeks 3`, the weekly viewer's Guitar is
  "not regular earlier" instead of "disappeared", because one of the three earlier
  weeks falls after they stopped. With `--weeks 2`, Guitar is outside both periods
  and does not appear.
- **A recent stop shows late.** Someone who stopped a week ago still has views in three
  of the four recent weeks, so the topic is "continuing".
- **A second burst is not reported as recent.** If a topic had a similar burst in the
  earlier period, the finding describes only the earlier one.
- **Ads count as views.** Takeout marks some records "From Google Ads", but the
  parser does not keep that marker.
- **One topic per channel is crude.** A channel covering several subjects gets one
  topic, and a single video cannot be corrected.
- **Slow habits look irregular.** A monthly series cannot be regular in a
  four-week period.
- **Channels are a weak stand-in for topics.** In a real export, most channels had
  too few views to interpret in a four-week period. A topic file helps.

## Run on a real export

The report was run on one real export. This showed that it handles a full history and
led to two changes: topics with older views are no longer described as new, and
topics with too few views are summarized. Nobody has yet checked whether the readings
match what the viewer remembers.

## How it fits the broader vision

Each finding already has the four parts proposed for the first report: observation,
interpretation, plausible alternative and records. The weekly spread that separates
a habit from a burst now also separates new interests from recent bursts.

Not started, and left for discussion: flagging one-off projects or misclassified
videos, and predicting a next topic.
