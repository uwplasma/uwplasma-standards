# Sources

All fetched text was treated as reference only and no code was run. SKILL.md is written in original words.

| Source | Type | Activity | Licence | Contains | Praised / criticised | Taken |
| --- | --- | --- | --- | --- | --- | --- |
| [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing) | Field guide ([WikiProject AI Cleanup](https://en.wikipedia.org/wiki/Wikipedia:WikiProject_AI_Cleanup)) | Active wiki page | CC BY-SA 4.0 | Content, vocabulary, grammar, formatting and chatbot-residue tells; list of ineffective indicators | Widely cited as the best guide (TechCrunch); vocabulary needs external corroboration. Warns that word tells drift | Inflated significance, trailing -ing clauses, copula avoidance, vague attribution, negative parallelism, rule of three, bold-label lists, "density not single hits", caution against detectors |
| [blader/humanizer](https://github.com/blader/humanizer) | Skill | Maintained | MIT | 26 ranked patterns, structure first, voice-sample override, text-as-data guard | Popular; issues are mostly localisation and install, little criticism of rules | Rank structure over words; single structural hit is enough; user sample overrides rules; leave clean text unchanged |
| [conorbronsdon/avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing) | Skill with detector and evals | Maintained | MIT | Detect/rewrite/edit modes, word tiers with density thresholds, Vale and pre-commit hooks | Most rigorous and self-critical; own audit found Tier 1 words barely separate human and model text; issues on false positives for learners. Heavy | Tiered word list with cluster rule, two-pass limit, protect code and quotes, never invent specifics. |
| [hardikpandya/stop-slop](https://github.com/hardikpandya/stop-slop) | Skill | Maintained | MIT | 8 rules, phrase and structure lists, before/after examples, 50-point score | Short and usable; hard bans (no adverbs, no passive, no dashes) over-apply and flatten voice | Fragment-run and "two beats three" ideas, before/after format; not the blanket bans |
| [theclaymethod/unslop](https://github.com/theclaymethod/unslop) | Skill | Maintained | None found | Rewrite, report, voice profile from samples, presets | Best at matching a person's voice | Idea only (match a sample). No text copied: no licence |
| [Google developer documentation style guide: tone](https://developers.google.com/style/tone) | Style guide | Maintained | CC BY 4.0 | Conversational not casual, no filler, no "simple/easy", direct actions | Standard reference for technical docs | Cut filler ("please note", "at this time"), plain words, read aloud, vary openings |
| [Habr: banning "not X but Y"](https://habr.com/en/articles/1032620/) | Blog experiment | n/a | Article | Ban on contrast constructions in generated text | One author; useful negative result | Do not ban real contrasts or hedges; ask for the structure you want |
| [Optimizely: in defense of the em dash](https://www.optimizely.com/field-notes/articles/in-defense-of-the-em-dash-and-everything-else-on-this-ai-tell-trial) | Essay | n/a | Article | Argues blandness, not punctuation, is the problem | Counterpoint to tell-hunting | Test: does the text take a position, have specific detail? |
| [ESLint AI policy](https://eslint.org/docs/head/contribute/ai-policy) (also Coder, Asterisk, Godot policy) | Maintainer policies | Current | Project docs | Disclose generated text, edit it down, answer review feedback yourself | Shows what maintainers reject: long generated PR text, pasted generated replies | Short PR bodies, answer reviewers directly with evidence |
| [ulfaslak de-slop gist](https://gist.github.com/ulfaslak/dea7f363b83a3c9548e1e3e114f7d21f), DEV/Substack de-slop prompt guides | Prompt files | Gist | Unstated | Pattern bans, "specific, concrete, falsifiable" rule | No measured results | "If a sentence can't be made specific, delete it" |

Not covered directly: no Reddit or Hacker News threads were read in full (searches surfaced blogs instead). Community claims below come from the write-ups and repo issues above. One engagement study could not be fetched and is not relied on.

## Top 5

1. **Wikipedia Signs of AI writing.** Best-sourced, structure-focused, and honest about what does not work.
2. **blader/humanizer.** Right priority (structure over words) and sensible voice-sample override; widely used.
3. **conorbronsdon/avoid-ai-writing.** Tiered thresholds and a self-audit that shows word lists are weak signals.
4. **Google developer style guide (tone).** The plain-technical-writing baseline the GitHub section builds on.
5. **ESLint and similar maintainer AI policies.** Say what reviewers actually reject in PRs and replies.

## Advice reported as ineffective

- Word-only ban lists: writers swap in near synonyms, and lists go stale as usage drifts (`delve`).
- Removing em dashes alone: fixes one surface tell and leaves the bland structure.
- Banning contrast, hedges or causal words outright: answers get shallower (Habr experiment).
- Automated detectors: high false-positive rates, worst on non-native writers.
- Rewrites that add fake personal anecdotes, typos or casual asides to look human: trade one tell for another.
- Blanket bans on passive voice or adverbs: flatten voice; passive is often right in methods text.
- "Write like a human" prompts: no source tested them; unclear.
