# C8 handoff (2026-11-30)

**C8 did not beat the strongest-window reference, so it is skipped. It found 80 quiet cries; the reference found 82 and
the gate is 89. Nothing passed all four gates, nothing was frozen, and no model should run on the fresh set yet.**

## 1. Experiment (development only, declared before scoring, run once)
Both arms use the same cached audio features, label-blind gain, groups and folds as C7: fit on three folds, set the
threshold on one, score the fifth. C8 adds a clip-level scorer with 14 inputs: the strongest-window score, two
neighbouring-window support scores, eight acoustic measurements and three differences from neighbours. Its inner
window scores never come from a model fitted on that group. Exact variant: `ml/c8/PROTOCOL.md`.

| Arm | Clean cries /148 | Quiet cries /148 | Clean false alerts /927 | Quiet false alerts /927 |
|---|---|---|---|---|
| **Gate** | **at least 126** | **at least 89** | **at most 13** | **at most 23** |
| Reference: unweighted strongest window | 141 | 82 (55.4 %) | 8 | 16 |
| **C8 clip scorer** | 141 | 80 (54.1 %) | 5 | 20 |

- **Gates:** each arm met every gate except quiet recall. The C8 quiet-recall Wilson 95 % interval is 46.0–61.9 %.
- **Compared with the reference:** C8 gained 7 quiet cries and lost 9. It added 7 quiet false alerts and removed 3. On
  clean non-cries it added 1 and removed 4. Clean cries were even (1 gained, 1 lost).
- **Target misses:** the reference missed 66 quiet cries. In 45, its strongest window scored at least 0.5 but stayed
  below the alert threshold. C8 found 7 of those 45. Another 163 quiet non-cry clips also scored at least 0.5 without a
  reference alert, and C8 alerted on 7. The reference score alone does not cleanly separate these groups.
- **Weights:** both neighbour-support weights were positive in every fold (mean +0.79 and +0.84; strongest window
  +1.89). Acoustic weights were smaller (mean absolute value at most 0.31). Inputs overlap, so these are not causes.

## 2. Status
**Passed (integrity checks, not model acceptance)**
- All of C7's reference alerts were reproduced, with thresholds within 1e-9. The cached inputs, C7 and C8 declared files
  and Codex's `screen.py` are unchanged. The baseline is FROZEN OK. 246 ML, tool and backend tests passed, 2 skipped.
- C8 read cached development scores only and opened no audio. Codex's fresh non-cry set, the final split, the spent C6
  check set and the hardware holdouts were untouched. In Codex's fresh-set folder, only `cry_review_queue.json` was
  opened. There was no playback, recording, board work, upload or Git action.

**Provisional**
- The reference meets three of the four gates on development data, but **fails quiet recall**. Its alert rule was compared
  with others on these groups, which C6, Codex's screens, C7 and C8 have all used, so its numbers may be optimistic. Its
  intervals also extend above the false-alert caps: up to 1.7 % clean (cap 1.5 %) and 2.8 % quiet (cap 2.5 %).
- Quiet audio is simulated, and each group has one 2.1 s excerpt. There is no continuous or board result.
- Known approximation: C8's scorer is fitted on window scores from two-fold models and applied to three-fold ones.
- The cry sources below are leads only. No cry evaluation set is ready.

## 3. Cry sources
### Local review queue: not ready
The queue has 190 app-install groups and one candidate file per group (126 `.3gp`, 64 `.caf`; 375 source files in all).
Codex reports that FFmpeg 9.0.2 decoded all 375. All 190 labels are still blank, and none were inferred here.
- **Checked (metadata only):** all 190 candidates are at least 2.1 s long. No queue group is in the manifest, no
  candidate's filename timestamp matches a manifest DonateACry clip, and no two candidates have the same decoded-audio
  hash.
- **Not checked:** whether any recording matches audio already in the manifest. Checking against the reserved test audio
  would mean opening it.
- **Infant identity:** an app-install ID is not an infant ID, so this queue cannot provide distinct infant IDs. Reason
  tags such as "hungry" come from the uploader and are not cry labels.
- **Needed:** a person listens without seeing model scores and marks cry, no cry or unclear, plus cry start and end
  times. A second listener reviews unclear clips. The 2.1 s evaluation excerpt must contain audible crying. This involves
  playback, so it needs separate approval.

### New sources (public metadata only)
Pages were read without login, form, accepted terms, audio or dataset download. Only published metadata was compared.

| Source | Labels and infant IDs | Fit | Licence and access | Overlap |
|---|---|---|---|---|
| **CryCeleb2023** ([card](https://huggingface.co/datasets/Ubenwa/CryCeleb2023), [paper](https://arxiv.org/html/2305.00969v7)) | 786 newborns, data organised by infant ID; 26,093 manually segmented cry expirations | Hospital; phone 10–15 cm from mouth. Most clips are 0.5–1 s and only 0.3 % exceed 4 s, but excerpts need 2.1 s. No surrounding audio | **Dataset: CC BY-NC-ND 4.0.** Login, accepting conditions and sharing Hugging Face account information required | Separate hospital study. Overlap with our sources is not mentioned; audio not checked |
| **EnesBabyCries1A** ([article](https://pmc.ncbi.nlm.nih.gov/articles/PMC11332224/), [OSF](https://osf.io/ru7na/)) | 24 babies; manually extracted cry sequences (676 after quality selection). ID labels in the released files were not verified | **Closest acoustic match:** French homes, recorder 1–4 m away, 44.1 kHz, mean sequence 49 s. Sequences were quality-selected and edited to cut noise | **No dataset licence found.** The article is CC BY 4.0, but the OSF record's licence field is empty. Parents consented to public sharing, which is not a reuse licence | Home study. DonateACry is discussed as a separate database; ESC-50 overlap is not mentioned; audio not checked |
| **HomeBank deBarbaro Cry** ([page](https://talkbank.org/homebank/access/Password/deBarbaroCry.html), [index](https://talkbank.org/homebank/access/index.html)) | 21 participants in the page header, 22 infants in its text, 26 in the index. Trained annotators; "crying" includes fussing. A search summary says filenames have participant numbers (not confirmed) | Home recordings (LENA, a wearable recorder) with context. 5 s clips overlap by 4 s, so they are not independent | **No licence name found.** Members only; notification form, data-use agreement, deletion after the project and citation apply | Home study in Austin. Overlap is not mentioned; audio not checked |

- **Best match: EnesBabyCries1A, if the authors confirm a licence and per-file infant IDs in writing.** Do not use 1B.
  Its cries were filtered by voicing and pitch, which could favour easier clips. Page conflicts: the article calls
  the OSF data EnesBabyCries1, while a [2025 preprint](https://arxiv.org/html/2509.02259v1) calls it EnesBabyCries2 and
  lists both 24 and 23 babies. Ask which release this is. The Nature and HAL pages could not be read. The PMC copy was
  partly read verbatim, and its data-availability section was not seen directly.
- **Backup: CryCeleb, if length metadata is sufficient.** It is the only source here with both infant IDs and a stated
  dataset licence. After approved access, use metadata to count training-split infants with one unedited expiration of
  at least 2.1 s. Do not join clips: that changes neighbouring-window evidence, and the NoDerivatives terms need review.
  Avoid its dev and test infants. The paper says they were chosen from the 200 whose birth and discharge cries were
  most similar, which could bias results. Requiring long clips also favours longer cries.
- **Before using any source:** save the licence text and version, access date and URL. Confirm project use and YAMNet
  overlap. YAMNet was trained on AudioSet; missing overlap information does not prove there is none. Keep all of an
  infant's recordings together and use one predeclared clip per infant. Compare IDs and available audio hashes only
  with sets that may be opened. Reserved test audio stays closed.

## 4. When Codex's fresh set is ready
### Run now: intake only, with no model scores
Use the final manifest. Codex, as the set's owner, should do any audio checks without showing model scores:
1. Record each clip's source, licence, category, source group, SHA-256 and label evidence. Confirm that each clip is
   non-cry, at least 2.1 s long and has a peak of at least 1e-4. Choose one eligible clip per group by a fixed rule.
2. Compare groups with **all 1,778** manifest groups, using manifest metadata only. Also compare original IDs, including
   Freesound IDs against ESC-50's. Remove duplicate sources and exact audio duplicates within the set. Flag AudioSet
   clips that YAMNet may have seen.
3. Save and hash the final manifest, with counts by category and the number of groups. Then **stop**. Do not run C7, C8
   or any other scorer on it.

### Hold: one evaluation, only if both conditions are met
1. Verified fresh cries are ready, with one excerpt from each distinct infant, a suitable licence and an overlap record.
2. Either one new candidate has passed development, or **you explicitly approve measuring the failed reference**. That
   would not make the reference ready for the board.

**Update (2026-11-30):** the scoring runner now exists (`ml/fresh_eval/HANDOFF.md`). It accepts only a candidate that
passed development, so measuring the failed reference would also need a declared runner change. No freeze script
or C6-cache check for the runner exists yet.

If you approve the reference, do these steps in order:
1. **Freeze:** use Codex's `fit_context` with weight 1. Score each C7 fold with a model fitted on the other four. Take
   the highest of the three window scores, and apply C7 `cut_for` once to those scores for all 927 development
   non-cries (caps 1.5 % clean, 2.5 % quiet). Refit on all 1,075 groups. Save and hash the weights and threshold. For a
   new candidate, follow its own declared freeze instead. C8 is not eligible.
2. **Build the scorer:** use C6's `excerpt`, `STARTS`, `SPAN_F`, `SPAN_Y`, `window_gain` and `CONDITIONS`, and its
   SHA-256 clip-ID seed for quiet audio. Test it on synthetic audio and permitted development clips, and require exact
   matches with the C6 cache. Then declare and hash the code, model, threshold, both manifests and the gates.
3. **Score once:** in the same run, score fresh cries and non-cries, clean and quiet, one excerpt per group. Run the
   frozen baseline as deployed (2-of-3 at 0.94) for comparison only. Do not change anything after scores appear.
4. **Report and decide:** with Nc cry groups and Nn non-cry groups, require **at least ceil(0.85 × Nc) clean and
   ceil(0.60 × Nc) quiet cries**, and **at most floor(0.015 × Nn) clean and floor(0.025 × Nn) quiet false alerts**.
   Report counts, categories and Wilson 95 % intervals, then mark both sets used. Do not retune on them.

**Hold if only the non-cry set is ready.** Scoring it would use up the set, but it cannot measure quiet recall, the gate
both models missed.

**Set size:** passing a point gate does not prove the true rate meets it. For a Wilson 95 % upper bound within the
false-alert cap, even **zero** false alerts need at least 253 clean and 150 quiet clips, so 253 groups if each supplies
both. Any false alert raises that. For a 60 % lower bound on quiet recall, 100 infants need at least 70 detections;
24 infants need 20. Extra clips from the same infant are not independent.

## 5. Decisions for you
1. May we contact the EnesBabyCries authors about the dataset licence, release name and per-file infant IDs?
   **(Recommended first.)**
2. If that does not work, may we request CryCeleb access and check only its length and infant metadata?
3. Who will review the local queue, and may they play those recordings?
4. Once both sets are ready, should we wait for a passing candidate (recommended) or measure the failed reference?

Files: `ml/c8/PROTOCOL.md`, `ml/c8/c8.py`, `ml/tests/test_c8.py`, `ml/reports/c8_protocol_declared.json`,
`ml/reports/c8_results.json` and `ml/reports/c8_screen.log`. To reproduce the declared calculation, run
`.venv/Scripts/python.exe -B ml/c8/c8.py screen` in a separate copy of the project with the results file absent. In this
project, the script refuses to run again while `c8_results.json` exists.
