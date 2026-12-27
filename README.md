# Does a second EEG channel improve sleep staging?

A subject-wise comparison of single-channel (Fpz-Cz) and dual-channel (Fpz-Cz + Pz-Oz) EEG for five-class sleep stage classification, with an interactive demo.

**Live demo:** [open the app](https://eeg-sleep-classifier.streamlit.app/).

> Research demonstration only. Not a medical or diagnostic tool.

## Study at a glance

| Item | Detail |
|---|---|
| Data | Sleep-EDF Database Expanded, Sleep-Cassette subset |
| Sample | 16 subjects, 32 nights, 38,269 epochs of 30 s |
| Stages | Wake, N1, N2, N3, REM |
| Features | 17 per channel (spectral, statistical, Hjorth) |
| Model | Random Forest, 500 trees |
| Validation | Leave-one-subject-out |

## Results

Pooled over all held-out epochs:

| Metric | Single channel | Dual channel |
|---|---:|---:|
| Macro-F1 | 0.597 | 0.614 |
| Accuracy | 68.6% | 70.5% |
| Cohen’s kappa | 0.568 | 0.592 |
| N1 F1-score | 0.179 | 0.197 |
| REM F1-score | 0.504 | 0.511 |

The median subject-level gain in Macro-F1 was 0.025, with improvement in 11 of 16 subjects. It was **not statistically significant** (one-sided Wilcoxon signed-rank test, p = 0.052), and no N1 or REM hypothesis was supported after Holm correction. A benefit of the second channel was not demonstrated; this does not show that the two configurations are equivalent.

## What the demo does

- Shows real EEG from both channels for different sleep stages.
- Plays a whole night, comparing both models with the expert’s scoring.
- Accepts another Sleep-EDF recording (PSG, with an optional hypnogram).

The demo models are trained on all 16 subjects. The results above come from leave-one-subject-out validation, not from the demo models. Model files and the demo recording are stored in the release `v1`.

## Run it locally

Requires Python 3.12.

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Files

| File | Purpose |
|---|---|
| `app.py` | Streamlit application |
| `pipeline.py` | Filtering, epoching and feature extraction |
| `design.py` | Night playback and result tables |
| `hero.py` | Opening panel with live EEG traces |

## Limitations

- 16 of 78 subjects, from a single database of healthy participants.
- Two EEG channels only; no EOG or EMG.
- One untuned classifier.

## Data credit

B. Kemp et al., *IEEE Trans. Biomed. Eng.*, 47(9), 2000, and A. Goldberger et al., *Circulation*, 101(23), 2000. Data from [PhysioNet](https://physionet.org/content/sleep-edfx/1.0.0/).
