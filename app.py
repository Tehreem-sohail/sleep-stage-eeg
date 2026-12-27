import tempfile
import urllib.request
from pathlib import Path
import joblib
import streamlit as st
from design import night_view, page_css
from hero import show_hero
from pipeline import analyse

HERE = Path(__file__).parent
DEMO = (HERE / "SC4011E0-PSG.edf", HERE / "SC4011EH-Hypnogram.edf")

st.set_page_config(page_title="EEG Sleep Staging | Single vs Dual Channel", page_icon=str(HERE / "icon.png"), layout="wide")
st.markdown(page_css(), unsafe_allow_html=True)
st.title("Does a second EEG channel improve sleep staging?")
st.markdown('<div class="lead">Watch one night scored by a sleep expert and by our two models. '
            "Research demonstration only, not a medical or diagnostic tool.</div>", unsafe_allow_html=True)


# Online only: files that are not in the folder are downloaded from the GitHub release.
RELEASE = "https://github.com/Tehreem-sohail/sleep-stage-eeg/releases/download/v1/"


@st.cache_resource(show_spinner="Getting the models and demo night (first start only)...")
def fetch_files():
    (HERE / "models").mkdir(exist_ok=True)
    for target in [HERE / "models" / "rf_single.joblib", HERE / "models" / "rf_dual.joblib", *DEMO]:
        if not target.exists():
            part = target.with_name(target.name + ".part")
            urllib.request.urlretrieve(RELEASE + target.name, part)
            part.rename(target)


fetch_files()


@st.cache_resource
def load_models():
    return {n: joblib.load(HERE / "models" / f"rf_{n}.joblib") for n in ("single", "dual")}


@st.cache_data(show_spinner=False, max_entries=3)
def run(psg_bytes, hyp_bytes, record_id):
    with tempfile.TemporaryDirectory() as folder:
        psg_path, hyp_path = Path(folder) / "psg.edf", None
        psg_path.write_bytes(psg_bytes)
        if hyp_bytes:
            hyp_path = Path(folder) / "hyp.edf"
            hyp_path.write_bytes(hyp_bytes)
        features, numbers, expert = analyse(psg_path, hyp_path, record_id if hyp_bytes else "SC4000E0")
    predictions = {n: m["model"].predict(features[m["features"]].to_numpy())
                   for n, m in load_models().items()}
    return numbers, expert, predictions

show_hero(DEMO)
if st.button("Show the demo night", type="primary"):
    if all(p.exists() for p in DEMO):
        st.session_state.night = (DEMO[0].read_bytes(), DEMO[1].read_bytes(), "SC4011E0")
    else:
        st.error("Put the two SC4011 EDF files in the same folder as app.py.")

with st.expander("Analyse another recording"):
    psg = st.file_uploader("PSG recording (*-PSG.edf)", type=["edf"])
    hyp = st.file_uploader("Expert hypnogram of the same recording (optional)", type=["edf"])
    if st.button("Analyse recording", disabled=psg is None):
        record_id = psg.name.split("-")[0]
        if hyp and not hyp.name.startswith(record_id[:6]):
            st.error("The PSG and hypnogram files belong to different recordings.")
        else:
            st.session_state.night = (psg.getvalue(), hyp.getvalue() if hyp else None, record_id)

if "night" in st.session_state:
    psg_bytes, hyp_bytes, record_id = st.session_state.night
    subject = f"{record_id[:3]}_{record_id[3:5]}"
    if subject in load_models()["dual"]["training_subjects"]:
        st.error(f"Subject {subject} was used to train these models, so agreement looks better than on a new person.")
    try:
        with st.spinner("Reading the night..."):
            numbers, expert, predictions = run(psg_bytes, hyp_bytes, record_id)
    except Exception as error:
        st.error(f"Could not analyse the files: {error}")
        st.stop()
    st.markdown(f'<div class="note">Recording {record_id}. One night cannot show which model is better.'
                + ("" if expert is not None else " No expert file, so the whole recording is shown unchecked.")
                + "</div>", unsafe_allow_html=True)
    st.iframe(night_view(numbers, expert, predictions), height=1270)

st.markdown('<div class="note">Data: Sleep-EDF Database Expanded, PhysioNet.</div>', unsafe_allow_html=True)
