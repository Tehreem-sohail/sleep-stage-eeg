"""Look of the app only. No predictions are calculated here."""
import base64
import json
from pathlib import Path

FONTS = Path(__file__).parent / "fonts"


def font_css():
    def face(family, weight, file):
        data = base64.b64encode((FONTS / file).read_bytes()).decode()
        return (f"@font-face{{font-family:'{family}';font-weight:{weight};"
                f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")
    return (face("Literata", 500, "literata-latin-500-normal.woff2")
            + face("Atkinson", 400, "atkinson-hyperlegible-latin-400-normal.woff2")
            + face("Atkinson", 700, "atkinson-hyperlegible-latin-700-normal.woff2"))


def page_css():
    return "<style>" + font_css() + """
html,body,.stApp,.stApp p,.stApp label,.stApp button{font-family:'Atkinson',sans-serif}
.stApp h1{font-family:'Literata',serif;font-weight:500;font-size:2.7rem;line-height:1.15;padding-bottom:.2rem}
.block-container{max-width:1180px;padding-top:2.5rem}
.lead{color:#B9BEDB;font-size:1.1rem;margin-bottom:1.2rem}
.note{color:#B9BEDB;font-size:.9rem}
</style>"""


TEMPLATE = """<!doctype html><meta charset="utf-8"><style>__FONTS__
*{box-sizing:border-box;margin:0}
body{padding:0 4px;background:#1B1E3A;color:#EEF0F7;font-family:'Atkinson',sans-serif}
h2{font:500 1.5rem 'Literata',serif;margin:30px 0 12px}
.sky{border-radius:18px;overflow:hidden;background:#252A4D}
canvas{display:block;width:100%;height:480px;cursor:pointer}
.bar{display:flex;gap:14px;align-items:center;padding:12px 18px}
button{font:700 1rem 'Atkinson',sans-serif;background:#F2B880;color:#1B1E3A;border:0;border-radius:24px;padding:9px 0;width:96px;cursor:pointer}
button:focus-visible,input:focus-visible{outline:3px solid #6FC3DF;outline-offset:2px}
input{flex:1;accent-color:#F2B880}
#clock{width:130px;text-align:right}
.now{display:grid;grid-template-columns:repeat(3,1fr);margin-top:18px;text-align:center}
.now div{padding:6px;border-left:1px solid #3A406B}.now div:first-child{border:0}
.now b{display:block;font:500 3rem 'Literata',serif}
.now small{color:#B9BEDB;font-size:.95rem;display:block}
table{width:100%;border-collapse:collapse;font-size:1.05rem}
td,th{padding:9px 6px;border-bottom:1px solid #3A406B;text-align:right;font-weight:400}
th{color:#B9BEDB}td:first-child,th:first-child{text-align:left}
p{color:#B9BEDB;line-height:1.55;max-width:75ch}
</style>
<div class="sky"><canvas id="c" aria-label="Sleep stages through the night"></canvas>
<div class="bar"><button id="play">Play night</button>
<input id="seek" type="range" min="0" value="0" aria-label="Move through the night"><span id="clock"></span></div></div>
<div class="now" id="now"></div>
<h2>This night in numbers</h2><table id="sum"></table>
<h2>Is the second channel needed?</h2>
<p>We tested it on 16 people, each time on a person the model had never seen. Two channels scored slightly higher,
but the difference was not statistically significant. A benefit was not shown, which is different from showing that both are equal.</p>
<table style="margin-top:10px"><tr><th>Study result (all 16 people)</th><th style="color:#6FC3DF">One channel</th><th style="color:#F2B880">Two channels</th></tr>
<tr><td>Macro-F1, all epochs pooled</td><td>0.597</td><td>0.614</td></tr>
<tr><td>Accuracy, all epochs pooled</td><td>68.6%</td><td>70.5%</td></tr>
<tr><td>N1 F1-score (the hardest stage)</td><td>0.18</td><td>0.20</td></tr></table>
<p style="margin-top:10px">Main test, per person: median Macro-F1 gain 0.025, higher in 11 of 16 people, p = 0.052.</p>
<script>
const D=__DATA__, $=id=>document.getElementById(id);
const NAME={expert:"Expert",single:"One channel",dual:"Two channels"}, COL={expert:"#EEF0F7",single:"#6FC3DF",dual:"#F2B880"};
const ROW=["W","REM","N1","N2","N3"], FULL={W:"Awake",REM:"REM",N1:"Light (N1)",N2:"Light (N2)",N3:"Deep (N3)"};
const keys=["expert","single","dual"].filter(k=>D[k]), N=D.t.length, T=D.t[N-1]+30;
const c=$("c"),g=c.getContext("2d"),seek=$("seek"); seek.max=N-1;
let i=0,playing=false,last=0,acc=0;
const hm=s=>Math.floor(s/3600)+" h "+String(Math.floor(s%3600/60)).padStart(2,"0")+" min";
function draw(){
 const r=devicePixelRatio||1,W=c.clientWidth,H=480;c.width=W*r;c.height=H*r;g.scale(r,r);
 const L=58,R=18,X=s=>L+(W-L-R)*s/T;
 const sky=g.createLinearGradient(0,0,W,0);sky.addColorStop(0,"#2B2F58");sky.addColorStop(.55,"#1F2247");sky.addColorStop(1,"#4A3B5C");
 g.fillStyle=sky;g.fillRect(0,0,W,H);
 keys.forEach((k,n)=>{const top=52+n*144,Y=s=>top+20+ROW.indexOf(s)*22;
  g.font="700 15px Atkinson";g.fillStyle=COL[k];g.fillText(NAME[k],L,top);
  g.font="12px Atkinson";ROW.forEach(s=>{g.fillStyle="#B9BEDB";g.fillText(s,18,Y(s)+4);g.fillStyle="rgba(238,240,247,.08)";g.fillRect(L,Y(s),W-L-R,1)});
  for(const [end,alpha] of [[N-1,.22],[i,1]]){g.globalAlpha=alpha;g.strokeStyle=COL[k];g.lineWidth=1.5;g.beginPath();
   for(let j=0;j<=end;j++){const x=X(D.t[j]),y=Y(D[k][j]);j&&D.t[j]-D.t[j-1]==30?g.lineTo(x,y):g.moveTo(x,y);g.lineTo(X(D.t[j]+30),y)}g.stroke()}
  g.globalAlpha=1;
  if(k!="expert"&&D.expert){g.fillStyle="#FF8FA3";for(let j=0;j<=i;j++)if(D[k][j]!=D.expert[j])g.fillRect(X(D.t[j]),top+116,Math.max(1,X(D.t[j]+30)-X(D.t[j])),7)}});
 if(D.expert){g.fillStyle="#FF8FA3";g.fillRect(W-R-210,16,10,10);g.fillStyle="#B9BEDB";g.font="13px Atkinson";g.fillText("differs from the expert",W-R-193,26)}
 const x=X(D.t[i]+15);g.fillStyle="rgba(242,184,128,.5)";g.fillRect(x,40,1.5,H-48);
 g.fillStyle="#FBE9C6";g.beginPath();g.arc(x,32,9,0,7);g.fill();g.fillStyle="#2A2E55";g.beginPath();g.arc(x+4,29,8,0,7);g.fill();
 $("clock").textContent=hm(D.t[i]);seek.value=i;
 $("now").innerHTML=keys.map(k=>{const v=D[k][i],note=k=="expert"?"scored by a sleep expert":!D.expert?"model prediction":v==D.expert[i]?"matches the expert":"differs from the expert";
  return `<div><small style="color:${COL[k]}">${NAME[k]}</small><b>${FULL[v]}</b><small style="${note[0]=="d"?"color:#FF8FA3":""}">${note}</small></div>`}).join("");
}
function tick(t){if(!playing)return;acc+=(t-last)/1000*N/30;last=t;const s=Math.floor(acc);if(s){acc-=s;i=Math.min(N-1,i+s);draw()}
 if(i>=N-1){playing=false;$("play").textContent="Play night";return}requestAnimationFrame(tick)}
$("play").onclick=()=>{playing=!playing;$("play").textContent=playing?"Pause":"Play night";if(playing){if(i>=N-1)i=0;last=performance.now();requestAnimationFrame(tick)}};
seek.oninput=()=>{i=+seek.value;draw()};
c.onclick=e=>{const s=(e.offsetX-58)/(c.clientWidth-74)*T;i=D.t.reduce((b,v,j)=>Math.abs(v-s)<Math.abs(D.t[b]-s)?j:b,0);draw()};
const count=(a,f)=>a.filter(f).length/2;
let rows=[["Time asleep",a=>hm(count(a,v=>v!="W")*60)],["Deep sleep (N3)",a=>hm(count(a,v=>v=="N3")*60)],["REM sleep",a=>hm(count(a,v=>v=="REM")*60)]];
if(D.expert)rows.push(["Epochs matching the expert",(a,k)=>k=="expert"?"reference":(100*a.filter((v,j)=>v==D.expert[j]).length/N).toFixed(1)+"%"]);
$("sum").innerHTML="<tr><th></th>"+keys.map(k=>`<th style="color:${COL[k]}">${NAME[k]}</th>`).join("")+"</tr>"+rows.map(([n,f])=>"<tr><td>"+n+"</td>"+keys.map(k=>"<td>"+f(D[k],k)+"</td>").join("")+"</tr>").join("");
i=N-1;document.fonts.ready.then(draw);addEventListener("resize",draw);
</script>"""


def night_view(numbers, expert, predictions):
    data = {"t": [int(n - numbers[0]) * 30 for n in numbers],
            "expert": None if expert is None else [str(v) for v in expert]}
    data |= {name: [str(v) for v in values] for name, values in predictions.items()}
    return TEMPLATE.replace("__FONTS__", font_css()).replace("__DATA__", json.dumps(data))
