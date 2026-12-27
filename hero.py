"""Opening panel: real EEG from the demo night. Display only, no predictions."""
import json
import numpy as np
import streamlit as st
from design import font_css
from pipeline import analyse, filtered_signals

NAMES = {"W": "Awake", "N1": "Drifting off (N1)", "N2": "Light sleep (N2)", "N3": "Deep sleep (N3)", "REM": "Dreaming (REM)"}


@st.cache_data(show_spinner="Reading the demo night...")
def examples(psg, hyp):
    signals = filtered_signals(psg)
    _, numbers, expert = analyse(psg, hyp, "SC4011E0")
    out = {}
    for stage in NAMES:
        best, run = (0, 0), 0
        for i, label in enumerate(expert):          
            run = run + 1 if label == stage else 0
            if run > best[0]:
                best = (run, i)
        if best[0]:
            start = (int(numbers[best[1] - best[0] // 2]) - 1) * 3000
            out[stage] = [np.round(s[start:start + 1000], 1).tolist() for s in signals.values()]
    return out


TEMPLATE = """<!doctype html><meta charset="utf-8"><style>__FONTS__
*{box-sizing:border-box;margin:0}
body{background:#1B1E3A;color:#EEF0F7;font-family:'Atkinson',sans-serif;overflow:hidden}
.wrap{display:grid;grid-template-columns:300px 1fr;gap:18px;background:#252A4D;border-radius:18px;padding:20px}
svg{width:100%;height:auto}
canvas{display:block;width:100%;height:230px}
.tabs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}
button{font:700 .95rem 'Atkinson',sans-serif;background:none;color:#EEF0F7;border:1px solid #565E95;border-radius:20px;padding:7px 14px;cursor:pointer}
button[aria-pressed=true]{background:#F2B880;border-color:#F2B880;color:#1B1E3A}
button:focus-visible{outline:3px solid #6FC3DF}
p{color:#B9BEDB;font-size:.85rem;margin-top:8px}
@media(max-width:700px){.wrap{grid-template-columns:1fr}svg{max-width:220px}}
</style>
<div class="wrap">
<svg viewBox="0 0 300 300" role="img" aria-label="Head from the side showing the two EEG sensor pairs">
<path d="M96 268 C98 238 92 228 74 226 C56 225 52 214 57 202 L44 196 C50 190 47 186 52 182 L32 170 C40 155 52 140 52 122 C54 66 104 30 164 32 C228 34 268 82 264 138 C262 178 236 198 228 222 C224 236 226 254 232 268" fill="#1F2247" stroke="#8C92C4" stroke-width="2"/>
<path d="M66 82 Q92 30 150 34" fill="none" stroke="#6FC3DF" stroke-width="5" stroke-linecap="round"/>
<path d="M236 70 Q268 112 262 156" fill="none" stroke="#F2B880" stroke-width="5" stroke-linecap="round"/>
<g fill="#6FC3DF"><circle cx="66" cy="82" r="8"/><circle cx="150" cy="34" r="8"/></g>
<g fill="#F2B880"><circle cx="236" cy="70" r="8"/><circle cx="262" cy="156" r="8"/></g>
<g fill="#EEF0F7" font-size="15" font-family="Atkinson"><text x="76" y="98">Fpz</text><text x="140" y="58">Cz</text><text x="208" y="92">Pz</text><text x="228" y="161">Oz</text></g>
<text x="150" y="292" fill="#B9BEDB" font-size="13" font-family="Atkinson" text-anchor="middle">Front pair and back pair of sensors</text>
</svg>
<div><div class="tabs" id="tabs"></div><canvas id="c" aria-label="EEG waves"></canvas>
<p>Real EEG from the demo recording, 10 seconds of a stage chosen by the sleep expert, filtered 0.3 to 35 Hz. Both traces use the same scale.</p></div></div>
<script>
const D=__DATA__,N=__NAMES__,c=document.getElementById("c"),g=c.getContext("2d");
const all=Object.values(D).flat(2).map(Math.abs).sort((a,b)=>a-b),scale=all[all.length-1]||1;
const still=matchMedia("(prefers-reduced-motion: reduce)").matches;
let cur=D.N3?"N3":Object.keys(D)[0],t0=performance.now();
for(const k in D){const b=document.createElement("button");b.textContent=N[k];b.dataset.k=k;
 b.onclick=()=>{cur=k;t0=performance.now();mark();if(still)draw(t0)};document.getElementById("tabs").appendChild(b)}
function mark(){document.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.k==cur))}
function draw(now){const r=devicePixelRatio||1,W=c.clientWidth,H=230;
 if(c.width!=W*r){c.width=W*r;c.height=H*r}g.setTransform(r,0,0,r,0,0);g.clearRect(0,0,W,H);
 const f=still?1:Math.min(1,(now-t0)/3500);
 [["Front: Fpz-Cz","#6FC3DF",65],["Back: Pz-Oz","#F2B880",175]].forEach(([name,col,y],n)=>{
  g.fillStyle=col;g.font="700 13px Atkinson";g.fillText(name,0,y-48);
  const v=D[cur][n],m=Math.floor(v.length*f);g.strokeStyle=col;g.lineWidth=1.3;g.beginPath();
  for(let i=0;i<m;i++){const x=W*i/(v.length-1),yy=y-Math.max(-1,Math.min(1,v[i]/scale))*55;i?g.lineTo(x,yy):g.moveTo(x,yy)}g.stroke()});
 if(!still)requestAnimationFrame(draw)}
mark();document.fonts.ready.then(()=>requestAnimationFrame(draw));
</script>"""


def show_hero(demo):
    psg, hyp = demo
    if not (psg.exists() and hyp.exists()):
        return
    st.iframe(TEMPLATE.replace("__FONTS__", font_css()).replace("__NAMES__", json.dumps(NAMES))
              .replace("__DATA__", json.dumps(examples(str(psg), str(hyp)))), height=460)
    # show the demo night on the first visit, so the page is never empty
    if "night" not in st.session_state:
        st.session_state.night = (psg.read_bytes(), hyp.read_bytes(), "SC4011E0")
