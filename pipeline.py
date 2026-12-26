"""Preprocessing copied from the research notebook, so that the app matches the study."""
import numpy as np
import pandas as pd
import pyedflib
from scipy.signal import butter, sosfiltfilt, welch
from scipy.stats import skew, kurtosis
from scipy.special import xlogy

FS, NPERSEG, NOVERLAP, EPS = 100, 400, 200, 1e-12
BANDS = {"delta": (0.5, 4), "theta": (4, 8), "alpha": (8, 12), "sigma": (12, 16), "beta": (16, 30)}
TOTAL_RANGE = (0.5, 30)
CHANNELS = {"EEG Fpz-Cz": "Fpz_Cz", "EEG Pz-Oz": "Pz_Oz"}
PIPE_EPOCH_SEC = 30
PIPE_FS = 100
PIPE_TOL = 1e-6
PIPE_CHANNELS = ["EEG Fpz-Cz", "EEG Pz-Oz"]
PIPE_STAGES = ["W", "N1", "N2", "N3", "REM"]
PIPE_BOUNDARY_WAKE = 60
PIPE_LABEL_MAPPING = {
    "Sleep stage W": "W",
    "Sleep stage 1": "N1",
    "Sleep stage 2": "N2",
    "Sleep stage 3": "N3",
    "Sleep stage 4": "N3",
    "Sleep stage R": "REM",
    "Movement time": None,
    "Sleep stage ?": None,
}


def build_epoch_table(record_id, psg_path, hyp_path):
    """Epoch mapping and EEG sample alignment for one recording.

    Returns (df_all_epochs, df_eligible_epochs, df_manifest, summary_dict).
    Stops with an error instead of handling a problem silently."""

    # 1. Recording ID, subject, night
    if not record_id.startswith("SC4") or len(record_id) < 6:
        raise ValueError(f"Unexpected recording ID format: {record_id}")
    subject_id = f"{record_id[:3]}_{record_id[3:5]}"
    night = int(record_id[5])
    if night not in (1, 2):
        raise ValueError(f"Unexpected night number in {record_id}")

    # 2. PSG file: start time, duration, EEG channel information
    psg_reader = pyedflib.EdfReader(str(psg_path))
    try:
        psg_start = psg_reader.getStartdatetime()
        psg_duration = psg_reader.getFileDuration()
        channel_labels = [x.strip() for x in psg_reader.getSignalLabels()]
        sample_frequencies = psg_reader.getSampleFrequencies()
        channel_sample_counts = psg_reader.getNSamples()
    finally:
        psg_reader.close()

    channel_info = {}
    for channel_name in PIPE_CHANNELS:
        if channel_labels.count(channel_name) != 1:
            raise ValueError(
                f"Missing or duplicate channel '{channel_name}' in {record_id}")
        index = channel_labels.index(channel_name)
        sampling_rate = float(sample_frequencies[index])
        if abs(sampling_rate - PIPE_FS) > PIPE_TOL:
            raise ValueError(
                f"{channel_name} in {record_id} is sampled at {sampling_rate} Hz, "
                f"expected {PIPE_FS} Hz")
        channel_info[channel_name] = (sampling_rate, int(channel_sample_counts[index]))

    # 3. Hypnogram file: annotations aligned to the PSG start time
    hyp_reader = pyedflib.EdfReader(str(hyp_path))
    try:
        hyp_start = hyp_reader.getStartdatetime()
        onsets, durations, descriptions = hyp_reader.readAnnotations()
    finally:
        hyp_reader.close()

    if psg_start is None or hyp_start is None:
        raise ValueError(f"Missing EDF start datetime: {record_id}")
    start_offset = (hyp_start - psg_start).total_seconds()

    df_ann = pd.DataFrame({
        "Annotation": descriptions,
        "Onset (seconds)": np.asarray(onsets, dtype=float) + start_offset,
        "Duration (seconds)": np.asarray(durations, dtype=float),
    })
    if df_ann.empty:
        raise ValueError(f"No annotations in the hypnogram of {record_id}")

    df_ann = df_ann.sort_values("Onset (seconds)").reset_index(drop=True)
    df_ann["End Time (seconds)"] = (
        df_ann["Onset (seconds)"] + df_ann["Duration (seconds)"]
    )

    if not np.isfinite(df_ann[["Onset (seconds)", "End Time (seconds)"]].to_numpy()).all():
        raise ValueError(f"Non-finite annotation time in {record_id}")
    if not (df_ann["Duration (seconds)"] > 0).all():
        raise ValueError(f"Non-positive annotation duration in {record_id}")
    if not (df_ann["Onset (seconds)"] >= -PIPE_TOL).all():
        raise ValueError(f"Negative annotation onset in {record_id}")

    gaps = int(((df_ann["Onset (seconds)"].to_numpy()[1:]
                 - df_ann["End Time (seconds)"].to_numpy()[:-1]) > PIPE_TOL).sum())

    # 4. Complete 30-second epochs inside the PSG duration
    epoch_records = []
    annotations_beyond_psg = 0

    for _, annotation in df_ann.iterrows():
        original_label = str(annotation["Annotation"]).strip()
        onset = float(annotation["Onset (seconds)"])
        end_time = float(annotation["End Time (seconds)"])

        for value, what in ((onset, "onset"), (end_time, "end")):
            if not np.isclose(value / PIPE_EPOCH_SEC,
                              round(value / PIPE_EPOCH_SEC), atol=PIPE_TOL):
                raise ValueError(f"Unaligned annotation {what} in {record_id}: {value}")

        mapped_label = PIPE_LABEL_MAPPING.get(original_label, "UNMAPPED")
        if mapped_label == "UNMAPPED":
            raise ValueError(
                f"Unsupported annotation label in {record_id}: '{original_label}'")
        label_status = "Excluded" if mapped_label is None else "Eligible"

        if end_time > psg_duration + PIPE_TOL:
            annotations_beyond_psg += 1

        usable_start = max(onset, 0)
        usable_end = min(end_time, psg_duration)
        usable_duration = max(0, usable_end - usable_start)

        number_of_epochs = int(np.floor((usable_duration + PIPE_TOL) / PIPE_EPOCH_SEC))

        for epoch_index in range(number_of_epochs):
            epoch_start = usable_start + epoch_index * PIPE_EPOCH_SEC
            epoch_end = epoch_start + PIPE_EPOCH_SEC
            epoch_records.append({
                "Recording ID": record_id,
                "Epoch Number": int(round(epoch_start / PIPE_EPOCH_SEC)) + 1,
                "Epoch Start (sec)": epoch_start,
                "Epoch End (sec)": epoch_end,
                "Original Annotation": original_label,
                "Mapped Label": mapped_label,
                "Label Status": label_status,
            })

    df_epochs = pd.DataFrame(epoch_records)
    if df_epochs.empty:
        raise ValueError(f"No epochs generated for {record_id}")
    if df_epochs.duplicated(["Recording ID", "Epoch Number"]).any():
        raise ValueError(f"Overlapping annotations (duplicate epochs) in {record_id}")

    df_eligible = df_epochs[df_epochs["Label Status"] == "Eligible"].copy()
    if df_eligible.empty:
        raise ValueError(f"No eligible epochs found for {record_id}")

    # 5. EEG sample boundaries of every eligible epoch
    df_manifest = df_eligible.copy().reset_index(drop=True)
    df_manifest["Subject ID"] = subject_id
    df_manifest["Night"] = night

    channel_duration_difference = {}

    for channel_name in PIPE_CHANNELS:
        sampling_rate, total_samples = channel_info[channel_name]

        start_positions = df_manifest["Epoch Start (sec)"].to_numpy() * sampling_rate
        end_positions = df_manifest["Epoch End (sec)"].to_numpy() * sampling_rate

        if (not np.allclose(start_positions, np.rint(start_positions), atol=1e-6)
                or not np.allclose(end_positions, np.rint(end_positions), atol=1e-6)):
            raise ValueError(
                f"Epoch boundaries do not align with sample positions for "
                f"{channel_name} in {record_id}")

        start_samples = np.rint(start_positions).astype(np.int64)
        end_samples = np.rint(end_positions).astype(np.int64)
        sample_counts = end_samples - start_samples
        expected_samples = int(round(PIPE_EPOCH_SEC * sampling_rate))

        if not np.all((start_samples >= 0) & (end_samples <= total_samples)
                      & (end_samples > start_samples)):
            raise ValueError(
                f"Epochs outside channel boundaries for {channel_name} in {record_id}")
        if not np.all(sample_counts == expected_samples):
            raise ValueError(
                f"Unexpected sample counts for {channel_name} in {record_id}")

        prefix = channel_name.replace(" ", "_")
        df_manifest[f"{prefix}_Start_Sample"] = start_samples
        df_manifest[f"{prefix}_End_Sample"] = end_samples
        df_manifest[f"{prefix}_Sample_Count"] = sample_counts

        channel_duration_difference[channel_name] = (
            total_samples / sampling_rate - psg_duration)

    summary = {
        "Recording ID": record_id,
        "Subject ID": subject_id,
        "Night": night,
        "PSG Duration (sec)": psg_duration,
        "Hypnogram Start Offset (sec)": start_offset,
        "Annotations": len(df_ann),
        "Annotations Beyond PSG End": annotations_beyond_psg,
        "Annotation Gaps": gaps,
        "Generated Epochs": len(df_epochs),
        "Eligible Epochs": len(df_eligible),
        "Excluded Epochs": int((df_epochs["Label Status"] == "Excluded").sum()),
        "Max Channel Duration Difference (sec)": max(
            abs(v) for v in channel_duration_difference.values()),
    }

    return df_epochs, df_eligible, df_manifest, summary


def apply_wake_trimming(df_manifest, boundary_epochs=PIPE_BOUNDARY_WAKE):
    """Keep up to `boundary_epochs` Wake epochs before the first and after the
    last non-Wake epoch. Returns (df_trimmed_manifest, df_trim_summary)."""

    if not (df_manifest["Label Status"] == "Eligible").all():
        raise ValueError("The manifest contains epochs that are not eligible.")
    if not df_manifest["Mapped Label"].isin(PIPE_STAGES).all():
        raise ValueError("The manifest contains labels outside the five classes.")

    trimmed_parts, summary_rows = [], []

    for recording_id, group in df_manifest.groupby("Recording ID", sort=True):

        group = group.sort_values("Epoch Number").copy()

        labels = group["Mapped Label"].astype(str).to_numpy()
        epoch_numbers = group["Epoch Number"].to_numpy()

        non_wake_positions = np.where(labels != "W")[0]
        if len(non_wake_positions) == 0:
            raise ValueError(f"No non-Wake epochs in {recording_id}")

        first_nw = int(epoch_numbers[non_wake_positions[0]])
        last_nw = int(epoch_numbers[non_wake_positions[-1]])
        last_epoch_number = int(epoch_numbers.max())

        keep_start = first_nw - boundary_epochs
        keep_end = last_nw + boundary_epochs

        kept = group[(group["Epoch Number"] >= keep_start)
                     & (group["Epoch Number"] <= keep_end)].copy()
        trimmed_parts.append(kept)

        leading_kept = int(((kept["Mapped Label"] == "W")
                            & (kept["Epoch Number"] < first_nw)).sum())
        trailing_kept = int(((kept["Mapped Label"] == "W")
                             & (kept["Epoch Number"] > last_nw)).sum())

        lead_window = first_nw - max(1, keep_start)
        trail_window = min(last_epoch_number, keep_end) - last_nw

        internal_orig = int(((group["Epoch Number"] > first_nw)
                             & (group["Epoch Number"] < last_nw)
                             & (group["Mapped Label"] == "W")).sum())
        internal_kept = int(((kept["Epoch Number"] > first_nw)
                             & (kept["Epoch Number"] < last_nw)
                             & (kept["Mapped Label"] == "W")).sum())

        non_wake_orig = set(group.loc[group["Mapped Label"] != "W", "Epoch Number"])
        non_wake_kept = set(kept.loc[kept["Mapped Label"] != "W", "Epoch Number"])

        if internal_orig != internal_kept:
            raise ValueError(f"Internal Wake changed in {recording_id}")
        if non_wake_orig != non_wake_kept:
            raise ValueError(f"Non-Wake epochs changed in {recording_id}")

        summary_rows.append({
            "Recording ID": recording_id,
            "Subject ID": group["Subject ID"].iloc[0],
            "Original Epochs": len(group),
            "Trimmed Epochs": len(kept),
            "Removed Epochs": len(group) - len(kept),
            "Leading Wake Retained": leading_kept,
            "Trailing Wake Retained": trailing_kept,
            "Leading Window Gaps": lead_window - leading_kept,
            "Trailing Window Gaps": trail_window - trailing_kept,
            "Internal Wake Original": internal_orig,
            "Internal Wake Retained": internal_kept,
        })

    df_trimmed = (
        pd.concat(trimmed_parts)
        .sort_values(["Recording ID", "Epoch Number"])
        .reset_index(drop=True)
    )
    df_summary = pd.DataFrame(summary_rows)

    if df_trimmed.duplicated(["Recording ID", "Epoch Number"]).any():
        raise ValueError("Duplicate epochs after trimming.")
    if len(df_trimmed) + df_summary["Removed Epochs"].sum() != len(df_manifest):
        raise ValueError("Epoch counts do not reconcile after trimming.")

    return df_trimmed, df_summary


def extract_channel_features(epochs, prefix):
    """Compute 17 features for every epoch of one EEG channel.

    epochs: array of shape (n_epochs, 3000). Returns a DataFrame with one
    row per epoch and column names starting with the given prefix.
    """
    epochs = np.asarray(epochs, dtype=np.float64)

    freqs, psd = welch(
        epochs, fs=FS, window="hann",
        nperseg=NPERSEG, noverlap=NOVERLAP, axis=-1
    )
    freq_step = freqs[1] - freqs[0]

    total_mask = (freqs >= TOTAL_RANGE[0]) & (freqs < TOTAL_RANGE[1])
    total_power = psd[:, total_mask].sum(axis=1) * freq_step

    band_power = {}
    for band_name, (low, high) in BANDS.items():
        band_mask = (freqs >= low) & (freqs < high)
        band_power[band_name] = psd[:, band_mask].sum(axis=1) * freq_step

    features = {}

    # Log absolute band power
    for band_name in BANDS:
        features[f"{prefix}_log_power_{band_name}"] = np.log10(
            band_power[band_name] + EPS
        )

    # Relative band power
    for band_name in BANDS:
        features[f"{prefix}_rel_power_{band_name}"] = (
            band_power[band_name] / (total_power + EPS)
        )

    # Total power
    features[f"{prefix}_log_total_power"] = np.log10(total_power + EPS)

    # Normalised spectral entropy (0 to 1)
    psd_total = psd[:, total_mask]
    probability = psd_total / psd_total.sum(axis=1, keepdims=True)
    features[f"{prefix}_spectral_entropy"] = (
        -xlogy(probability, probability).sum(axis=1)
        / np.log(psd_total.shape[1])
    )

    # Statistical features
    features[f"{prefix}_std"] = epochs.std(axis=1)
    features[f"{prefix}_skewness"] = skew(epochs, axis=1)
    features[f"{prefix}_kurtosis"] = kurtosis(epochs, axis=1)

    # Hjorth mobility and complexity
    diff_1 = np.diff(epochs, axis=1)
    diff_2 = np.diff(diff_1, axis=1)

    var_0 = epochs.var(axis=1)
    var_1 = diff_1.var(axis=1)
    var_2 = diff_2.var(axis=1)

    mobility = np.sqrt(var_1 / (var_0 + EPS))
    complexity = np.sqrt(var_2 / (var_1 + EPS)) / (mobility + EPS)

    features[f"{prefix}_hjorth_mobility"] = mobility
    features[f"{prefix}_hjorth_complexity"] = complexity

    return pd.DataFrame(features)

def filtered_signals(psg_path):
    sos = butter(4, [0.3, 35.0], btype="bandpass", fs=100.0, output="sos")
    out = {}
    with pyedflib.EdfReader(str(psg_path)) as reader:
        labels = [x.strip() for x in reader.getSignalLabels()]
        for channel in CHANNELS:
            if labels.count(channel) != 1:
                raise ValueError(f"The file has no '{channel}' channel.")
            i = labels.index(channel)
            if not np.isclose(reader.getSampleFrequency(i), FS):
                raise ValueError(f"{channel} must be sampled at 100 Hz.")
            out[channel] = sosfiltfilt(sos, np.asarray(reader.readSignal(i), dtype=np.float64))
    return out


def analyse(psg_path, hyp_path=None, record_id="SC4000E0"):
    """Return (features, epoch_numbers, expert_labels or None)."""
    signals = filtered_signals(psg_path)
    if hyp_path is None:
        count = min(len(s) for s in signals.values()) // 3000
        numbers = np.arange(1, count + 1)
        starts, expert = np.arange(count) * 3000, None
    else:
        _, _, manifest, _ = build_epoch_table(record_id, psg_path, hyp_path)
        trimmed, _ = apply_wake_trimming(manifest)
        numbers = trimmed["Epoch Number"].to_numpy()
        starts = trimmed["EEG_Fpz-Cz_Start_Sample"].to_numpy()
        expert = trimmed["Mapped Label"].to_numpy()
    if len(numbers) == 0:
        raise ValueError("The recording has no complete 30-second epoch.")
    index = starts[:, None] + np.arange(3000)
    parts = [extract_channel_features(signals[c][index], p) for c, p in CHANNELS.items()]
    return pd.concat(parts, axis=1), numbers, expert
