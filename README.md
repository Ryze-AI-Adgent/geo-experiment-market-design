<!-- ryze-readme-header-v7 -->

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-geo-experiment-market-design&amp;utm_content=readme_logo">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/ryze-wordmark-dark.png">
      <img alt="Ryze AI" src="assets/ryze-wordmark-light.png" width="270">
    </picture>
  </a>
</p>

<h1 align="center">Ryze AI - Geo Experiment Market Design</h1>

<p align="center">Find a control market for a geo experiment using weekly data from before the test. The CLI filters out pairs with known spillover and checks how closely each selected pair matches on weeks reserved for validation.</p>

<p align="center"><a href="#workflow-preview">Workflow preview</a> · <a href="#quick-start">Quick start</a> · <a href="#related-ryze-repositories">Related repositories</a> · <a href="#license">License</a></p>

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-geo-experiment-market-design&amp;utm_content=readme_badge"><img alt="Ryze AI" src="https://img.shields.io/badge/Ryze_AI-FF6B35"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-16a34a"></a>
</p>

## Workflow preview

<p align="center"><img src="assets/features/skill-and-ryze.gif" width="1280" height="640" alt="Ryze AI - Geo Experiment Market Design workflow comparison"></p>

| Capability | Without [Ryze](https://www.get-ryze.ai/) | With [Ryze](https://www.get-ryze.ai/) |
| --- | :---: | :---: |
| Choose an eligible control from the supplied market data | ✅ | ✅ |
| Apply spillover exclusions and use holdout thresholds set before the run | ✅ | ✅ |
| Repeat the same check for sensitivity to timing | ✅ | ✅ |
| Read recent delivery by market from a connected ad account when geographic data is available | ❌ | ✅ |
| Screen potential markets using current spend from connected campaigns | ❌ | ✅ |
| Compare recent market trends in connected analytics before finalizing the test data | ❌ | ✅ |

The tool screens candidate geographies for an experiment using your inputs without Ryze. [Connect Ryze](https://help.get-ryze.ai/claude/connect) to save time reviewing connected campaign data while planning the test.

## Quick start

Use Python 3.10 or later and make sure you can read both local input files. Extract the ZIP, open a terminal in the extracted folder, and run the command below.

```sh
python -B design.py --panel examples/geo-week.csv --design examples/design.yaml
```

The example covers two candidate markets and three possible controls. Each candidate passes with the control shown below.

| Candidate | Selected donor | Training RMSE | Holdout RMSE |
| --- | --- | ---: | ---: |
| candidate-a | donor-a | 0 | 2 |
| candidate-b | donor-b | 0 | 2 |

The CLI excludes candidate-a paired with donor-0-spill. In the two holdout weeks, candidate-a records 100 and 120. The values predicted from donor-a are 98 and 118. The holdout RMSE is √((2² + 2²) / 2) = 2, in the same units as the outcome.

To see a rejected design, run again with the same data and use `examples/weak-design.yaml`. The CLI chooses the same controls, but both fail the tighter holdout threshold. It exits with code 2 and reports `design_rejected`. Exit code 1 means an input error, such as a missing week. Run `python -B -m unittest discover -s tests -v` to test passing and rejected designs, changes to holdout data, and missing weeks.

## Input and method

- Use a UTF-8 CSV with `geo,week_start,outcome`. Use the same metric in every market and consecutive weeks that start on Mondays. Include a row for each selected market in each week of the design. A missing row causes an input error. Outcomes must be nonnegative and may have up to 12 digits before the decimal point and six after it. The CLI ignores other markets and dates outside the design window.
- The `design.yaml` examples use JSON syntax, which YAML 1.2 accepts and Python can read without a separate parser. Use the exact version-1 keys in the examples. List up to 30 candidate IDs and 30 donor IDs. Keep the lists separate and give a reason for each excluded pair. Set `train_start`, `holdout_start`, and `pre_period_end` before you run. The holdout starts with the `holdout_start` week and includes the end week. Use at least two holdout weeks and enough training weeks to form complete blocks.
- For each eligible pair, multiply the donor values by the ratio of the candidate's training mean to the donor's training mean. Both means must be positive. Rank donors by training RMSE and break ties by donor ID. Check the chosen donor on the holdout weeks using the same multiplier and keeping the donor fixed. Divide the training and holdout RMSEs by the candidate's training mean before checking the thresholds. The outcomes should follow comparable patterns with reasonably stable relative levels.
- The report also checks how much the result depends on timing. With a fixed random seed, it repeatedly shuffles equal-length blocks of consecutive donor training weeks. A shuffle can recur across draws. Weeks stay in order inside each block, and every draw uses the same fitted scale because it depends on the means. The report shows the median RMSE across shuffles and how many shuffles fit as well as or better than the original week order. Use 19-999 draws and at least three blocks of 2-52 weeks each. The equal-length blocks must cover all training weeks. This check provides no p-value or power estimate.
- Each candidate is a separate option for a test with one treatment market. The design passes if at least one candidate meets both thresholds set in advance. The report also shows which candidates failed. It does not assign multiple treatments or check whether experiments reuse the same donor markets.

Use dates from before the experiment. A pass shows that the markets matched historically after applying the exclusions you supplied. The method does not assign the treatment, detect spillover beyond the listed pairs, forecast shocks, estimate power, or measure causal lift. The sample data is small enough to check by hand.

The local CLI lets you inspect and reproduce the date split, inputs, thresholds, and decisions without a notebook or hosted service.

[Google Research on matched markets for geo experiments](https://research.google/pubs/a-time-based-regression-matched-markets-approach-for-designing-geo-experiments/) · [GeoLift methodology](https://facebookincubator.github.io/GeoLift/docs/Methodology/)

## Related [Ryze](https://www.get-ryze.ai/) repositories

- [Ryze AI - Google Ads Claude Skills for Audits, Search Terms, Smart Bidding, Performance Max, and Budget Pacing](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-google-ads-skills): Google Ads Claude skills by [Ryze AI](https://www.get-ryze.ai/) for account audits, search terms, Smart Bidding, and Performance Max.
- [Ryze AI - Conversion Tracking Claude Skills for Google Ads, Meta Ads, and GA4](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-conversion-tracking-skills): Claude skills to audit conversion counts, reconcile order IDs and gate checkout tracking changes from exports.
- [Ryze AI - Google Ads + Meta Ads + GA4 - MCP Server](https://github.com/Ryze-AI-Adgent/ryze-google-ads-meta-ads-ga4-mcp-client-guides): Setup guides, example prompts, and a tool reference for using Google Ads, Meta Ads, and GA4 through the hosted [Ryze AI](https://www.get-ryze.ai/) MCP connector.

## License

[MIT](LICENSE)

See [NOTICE](NOTICE) for attribution.

---

<p align="center"><a href="https://www.get-ryze.ai/">Ryze AI</a> · <a href="https://help.get-ryze.ai/">Help Center</a></p>
