"use strict";
const $ = id => document.getElementById(id);
const fmt = (v,n=0) => Number.isFinite(v) ? v.toLocaleString("fr-FR",{minimumFractionDigits:n,maximumFractionDigits:n}) : "—";
const sign = v => Number.isFinite(v) ? (v>0?"+":"")+fmt(v,1) : "—";
const pct = x => Number.isFinite(x) ? fmt(100*x,1)+" %" : "—";
const safe = value => String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const interval = ci => ci ? `[${sign(ci[0])} · ${sign(ci[1])}]` : "Non estimé";
const time = d => d.toLocaleTimeString("fr-FR");
const names = {romand:"Chibre romand",pique:"Pique double",tournoi:"Tournoi",ouvert:"Ouvert",strict:"Strict",libre:"Libre",
   "last.pt":"Réseau actuel","best.pt":"Champion",heuristique:"Bot heuristique",simple:"Bot simple",aleatoire:"Aléatoire",
   joueur_local:"Joueur local",swisslos:"Archives",csv_atout:"Choix d’atout"};
const label = id => safe(names[id]||String(id).replace(/^gen-0*(\d+)\.pt/,"G$1"));
const score = v => `<b class="${v>0?'pos':v<0?'neg':''}">${sign(v)}</b>`;
const cover = (title,detail) => `<div class="blank"><b>${title}</b><p>${detail}</p></div>`;
const icons = [
'M6 18l-2 1-3-12 10-3 1 3 M9 8l11-1 2 14-11 1z M15 11l3 3-2 4-3-3z',
'M4 13l-1-8h18l-1 8-3 6H7z M9 22h6 M12 19v3 M3 7H1v4l4 3 M21 7h2v4l-4 3 M8 9h8',
'M12 2l10 5-10 5L2 7z M2 12l10 5 10-5 M2 17l10 5 10-5',
'M3 18a10 10 0 1 1 18 0H3z M12 15l5-6 M6 13h1 M11 8h1'
];
function metric(i,title,value,unit=""){
  return `<div class="metric"><div class="ico"><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="${icons[i]}"/></svg></div><div><span>${title}</span><b>${value} <small>${unit}</small></b></div></div>`;
}
function options(id,keys,all=false){
  const element=$(id), old=element.value;
  const html=(all?'<option value="">Toutes les variantes</option>':"")+keys.map(k=>`<option value="${safe(k)}">${label(k)}</option>`).join("");
  if(element.dataset.keys===html)return;
  element.dataset.keys=html;
  element.innerHTML=html;
  element.value=keys.includes(old)?old:all?"":keys.includes("romand")?"romand":keys[0];
}
function table(head,rows){
  return `<div class="scroll"><table><thead><tr>${head.map(s=>"<th>"+s+"</th>").join("")}</tr></thead><tbody>${rows.map(row=>"<tr>"+row.map(s=>"<td>"+s+"</td>").join("")+"</tr>").join("")}</tbody></table></div>`;
}
let D=JSON.parse($("initial").textContent), unit="points", duelUnit="partie", view="niveau", expand=false;
function counters(){
  const l=D.last,active=D.running;
  document.body.classList.toggle("live",active);
  $("etat").textContent=active?(D.stopping?"Fin du lot en cours":"Entraînement en cours"):D.status==="sauve"&&D.saved?"Arrêté · modèle sauvegardé":D.status==="erreur"?"Erreur · voir la console":D.saved?"Entraînement arrêté":"En attente";
  $("stop").hidden=!D.session;
  $("stop").disabled=D.stopping;
  $("stop").textContent=D.stopping?"Sauvegarde en cours…":"Sauvegarder et arrêter";
  $("saved").textContent=D.saved?"Sauvegarde du "+new Date(D.saved*1000).toLocaleString("fr-CH",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit"}):"Aucune sauvegarde";
  $("serie").textContent="Série "+D.name+(l.device?"  /  "+(l.device==="cuda"?"GPU · CUDA":"CPU"):"");
  const rl=l.type==="rl";
  $("counts").innerHTML=rl?
    metric(0,"Donnes jouées",fmt(l.donnes))+metric(1,"Parties terminées",fmt(l.parties))+
    metric(2,"Génération",fmt(D.generation),"Champion G"+D.best)+metric(3,active?"Débit du dernier lot":"Dernier débit",fmt(l.donnes_s),"donnes/s"):
    metric(0,"Exemples vus",fmt(l.exemples||0))+metric(1,"Époques terminées",fmt(l.epoque||0))+
    metric(2,"Mises à jour",fmt(l.etape||0))+metric(3,"Dernier débit",fmt(l.exemples_s),"exemples/s");
  $("footer").textContent=active?"Fermer cet onglet laisse l’entraînement en cours.":"Une donne compte 9 plis. Une partie s’achève à l’objectif de points.";
  $("clock").textContent="Actualisé à "+time(new Date())+" · Suivi local";
  const task=D.task, t=$("track");
  t.hidden=true;
  if(task && active && task.max>0){
    t.hidden=false;
    t.innerHTML=`<div class="split"><b>${safe(task.label)}</b><span>${fmt(task.value)} / ${fmt(task.max)} · ${fmt(task.value/task.max*100)} %</span></div><progress max="${task.max}" value="${task.value}"></progress>`;
  }
}
function lineChart(target,points,base,format,detail=false){
  if(!points.length){target.innerHTML=cover("En attente de mesures","");return;}
  const w=Math.max(210,target.clientWidth),h=target.clientHeight||210,pad=41,top=12,end=w-14,bottom=h-28;
  const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
  if(base!==null)ys.push(base);
  let lo=Math.min(...ys),hi=Math.max(...ys);
  const gap=(hi-lo||1)*.14;
  lo-=gap;hi+=gap;
  const tick=Math.max(.001,(hi-lo)/4),scale=10**Math.floor(Math.log10(tick));
  const step=[1,2,2.5,5,10].find(m=>m*scale>=tick)*scale;
  lo=Math.floor(lo/step)*step;hi=Math.ceil(hi/step)*step;
  const X=x=>pad+(x-xs[0])/(xs.at(-1)-xs[0]||1)*(end-pad), Y=y=>top+(hi-y)/(hi-lo)*(bottom-top);
  const coords=points.map(p=>X(p.x).toFixed(2)+","+Y(p.y).toFixed(2)).join(" ");
  let grid="";
  for(let k=0;k<=Math.round((hi-lo)/step);k++){
    const value=lo+step*k,y=Y(value);
    grid+=`<path d="M${pad} ${y}H${end}" stroke="#e0e6dd"/><text x="${pad-9}" y="${y+4}" text-anchor="end">${fmt(value,step<1?step<.1?3:2:step%1?1:0)}</text>`;
  }
  const n=Math.min(points.length,Math.max(2,Math.floor(w/(detail?87:70))));
  for(let i=0;i<n;i++){
    const x=xs[Math.round(i*(points.length-1)/(n-1||1))];
    grid+=`<text x="${X(x)}" y="${h-5}" text-anchor="${i===n-1?'end':i===0?'start':'middle'}">${detail?"":"G"}${fmt(x)}</text>`;
  }
  const first=X(xs[0]),last=X(xs.at(-1)),uid=target.id;
  const dots=points.length>70?"":points.map(p=>`<circle cx="${X(p.x)}" cy="${Y(p.y)}" r="2.8" fill="#057557"/>`).join("");
  const focus=detail?"":`<g visibility="hidden"><line y1="${top}" y2="${bottom}" stroke="#518475" stroke-dasharray="3 4"/><circle r="5" fill="#067656" stroke="white" stroke-width="2"/></g>`;
  target.innerHTML=`<svg role="img" aria-label="${detail?'Courbe par étape':'Évolution par génération'}" viewBox="0 0 ${w} ${h}">
    <defs><linearGradient id="fill-${uid}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#1e9b75" stop-opacity=".22"/><stop offset="1" stop-color="#1e9b75" stop-opacity=".015"/></linearGradient></defs>
    ${grid}<polygon points="${first},${bottom} ${coords} ${last},${bottom}" fill="url(#fill-${uid})"/>
    ${base===null?"":`<path d="M${pad} ${Y(base)}H${end}" stroke="#778b82" stroke-width="1.6" stroke-dasharray="5 5"/>`}
    <polyline points="${coords}" stroke="#087654" stroke-linejoin="round" stroke-width="${detail?2:3}" fill="none"/>${dots}
    <circle cx="${last}" cy="${Y(points.at(-1).y)}" r="6" fill="#047655" stroke="#fffefa" stroke-width="2"/>${focus}</svg>`;
  if(detail)return;
  target.tabIndex=0;
  target.setAttribute("aria-label","Explorer les générations avec les flèches");
  const mark=target.querySelector("g"), tip=document.createElement("div");
  tip.className="tip";tip.hidden=true;target.append(tip);
  let index=points.length-1;
  function show(i){
    const p=points[i],x=X(p.x);index=i;
    mark.setAttribute("visibility","visible");mark.setAttribute("transform",`translate(${x},0)`);
    mark.querySelector("circle").setAttribute("cy",Y(p.y));
    tip.innerHTML=`<b>G${p.x} · ${format(p.y)}</b><br>${fmt(p.d)} donnes jouées${p.ci?"<br>IC 95 % · "+interval(p.ci):""}`;
    tip.hidden=false;tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x> w/2?x-12-tip.offsetWidth:x+12))+"px";
  }
  target.onpointermove=e=>{
    const x=e.clientX-target.getBoundingClientRect().left;
    show(xs.reduce((best,v,i)=>Math.abs(X(v)-x)<Math.abs(X(xs[best])-x)?i:best,0));
  };
  target.onpointerleave=target.onblur=()=>{tip.hidden=true;mark.setAttribute("visibility","hidden")};
  target.onkeydown=e=>{
    if(!["ArrowRight","ArrowLeft"].includes(e.key))return;
    e.preventDefault();show(Math.min(points.length-1,Math.max(0,index+(e.key==="ArrowRight"?1:-1))));
  };
}
function drawTrend(track){
  const values=track?.points||[], end=values.at(-1), wins=unit==="wins";
  $("units").hidden=!end;
  $("curveTitle").textContent=end?"Face au bot de référence":"Niveau de jeu";
  if(!end){
    $("summary").textContent="";
    $("legend").textContent="";
    $("graph").innerHTML=cover("En attente du premier contrôle",D.last.type==="rl"?"La courbe apparaît après la première génération évaluée.":"L’imitation prépare le réseau. Les comparaisons commencent avec le jeu par équipes.");
    return;
  }
  const delta=end.gain_initial, ci=end.ic_gain;
  const verdict=!(end.generation&&ci&&track.paires>=30)?"À confirmer":ci[0]>0?"En progrès":ci[1]<0?"En recul":"Écart incertain";
  const css=verdict==="En progrès"?"":verdict==="En recul"?"bad":"mid";
  const value=wins?p=>p.taux_victoire*100:p=>p.ecart;
  const format=wins?x=>fmt(x,1)+" %":v=>sign(v)+" pts";
  const diff=Number.isFinite(delta)?`${sign(delta)} points par donne par rapport à G0${ci&&end.generation?" · IC 95 % "+interval(ci):""}`:"Génération "+end.generation+" · Comparaison au bot heuristique";
  $("summary").innerHTML=`<div class="big"><b>${format(value(end))}</b><span>${wins?"de victoires":"par donne"} · G${end.generation}</span><em class="chip ${css}">${verdict}</em></div><div class="note">${diff}</div>`;
  lineChart($("graph"),values.map(p=>({x:p.generation,y:value(p),d:p.donnes,ci:wins?null:p.ic_points})),wins?50:0,format);
  $("legend").innerHTML=`<span class="key"><i></i>IA par génération</span><span class="key"><i class="dash"></i>${wins?"50 %":"Égalité"}</span><span>Mêmes ${fmt(2*track.paires)} donnes · Places échangées</span>`;
}
function drawDuel(profile){
  const entries=D.results.filter(r=>r.profil===profile && r.contre==="gen-000000.pt" && r.generation>0 && /^(gen-\d+|last)\.pt$/.test(r.modele));
  const d=entries.find(r=>r.unite===duelUnit)||entries[0];
  const head='<div class="cap">Duel contre l’IA de départ</div>';
  if(!d){
    const best=D.gates.filter(g=>g.promotion).at(-1);
    const text=best?`La génération ${best.generation} a remporté la dernière promotion. Elle sert maintenant de référence pour les suivantes.`:"Le modèle de départ sert de référence jusqu’à ce qu’une génération le dépasse.";
    $("duel").innerHTML=head+`<h2>Champion actuel · G${D.best}</h2><div class="blank"><span>♛</span><p>${text}</p></div><p class="score">Pour mesurer le duel direct, lancez EVALUER.bat.</p>`;
    return;
  }
  const full=d.unite==="partie",lost=d.rencontres-d.victoires-d.nuls;
  const choice=entries.some(r=>r.unite!==d.unite)?`<div class="toggle"><button data-duel="partie" aria-pressed="${full}">Parties</button><button data-duel="donne" aria-pressed="${!full}">Donnes</button></div>`:"";
  $("duel").innerHTML=head+`<div class="row switchrow"><h2>G${d.generation} contre G0</h2>${choice}</div>
    <p>${fmt(d.rencontres)} ${full?"parties complètes":"donnes seules"} · ${label(profile)}</p>
    <div class="pair"><svg class="donut" role="img" aria-label="${pct(d.taux_victoire)} de victoires" viewBox="0 0 140 140">
      <circle cx="70" cy="70" r="60" stroke="#699487" stroke-width="11" fill="none"/>
      <circle cx="70" cy="70" r="60" stroke="#ffd380" stroke-width="11" fill="none" transform="rotate(-90 70 70)" pathLength="100" stroke-dasharray="${d.taux_victoire*100} 100"/>
      <text x="70" y="70" text-anchor="middle" fill="white" font-size="26" font-weight="700">${pct(d.taux_victoire)}</text>
      <text x="70" y="89" text-anchor="middle" fill="#c9e3d8" font-size="13">de victoires</text></svg>
      <div class="wins"><div><i></i>Victoires <b>${fmt(d.victoires)}</b></div><div><i class="lost"></i>Défaites <b>${fmt(lost)}</b></div><div><i class="tie"></i>Nuls <b>${fmt(d.nuls)}</b></div></div></div>
    <div class="score"><b>${sign(d.ecart)} pts</b> par ${full?"partie":"donne"}</div><div class="note">Écart moyen · IC 95 % ${interval(d.ic_points)}</div>
    <div class="note">${d.generation===D.generation?"Dernière génération testée":"Dernier duel à G"+d.generation+" · Réseau seul"}</div>`;
}
function drawRanks(track){
  const points=track?.points||[];
  $("ranks").hidden=!points.length;
  if(!points.length)return;
  const rows=points.slice(expand?0:-5).reverse().map(p=>[
    `<b>G${p.generation}</b>${D.best===p.generation?'<span class="tag">Champion</span>':""}`,fmt(p.donnes),pct(p.taux_victoire),
    score(p.ecart),score(p.gain_initial),interval(p.ic_gain)
  ]);
  $("ranks").innerHTML=`<div class="row"><h2>Générations</h2>${points.length>5?`<button id="showAll" class="link">${expand?"Voir les 5 dernières":"Voir les "+points.length+" générations"} ↓</button>`:""}</div>`+
    table(["Génération","Donnes jouées","Victoires","Écart au bot","Gain sur G0","IC 95 % du gain"],rows)+
    '<p>Le gain compare les deux réseaux face au même bot. Si l’intervalle à 95 % contient zéro, le sens du progrès reste incertain. Le champion est sélectionné séparément par duel.</p>';
}
function drawEvals(){
  options("evalProfil",[...new Set(D.results.map(r=>r.profil))],true);
  const sel=$("evalProfil").value, u=$("evalUnit").value;
  const rows=D.results.filter(r=>(!sel||r.profil===sel)&&(!u||r.unite===u)).map(r=>[
    label(r.profil),label(r.modele)+(r.modele==="last.pt"&&r.generation!=null?" · G"+r.generation:""),label(r.contre),
    fmt(r.rencontres)+" "+safe(r.unite)+"s",pct(r.taux_victoire),score(r.ecart),interval(r.ic_points),sign(r.elo_relatif),
    new Date(r.utc).toLocaleString("fr-CH")
  ]);
  $("evals").innerHTML=rows.length?table(["Variante","Modèle","Adversaire","Volume","Victoires","Écart","IC 95 % · pts","Elo relatif","Date"],rows):cover("Pas encore de résultat","Utilisez EVALUER.bat pour lancer un duel.");
}
function drawDetails(){
  const src=Object.entries(D.sources).map(([k,v])=>label(k)+" · "+fmt(v)).join(", ");
  const test=Object.entries(D.test).filter(([k,v])=>v.n).map(([k,v])=>safe(k)+" "+pct(v.precision)).join(" · ");
  $("intro").innerHTML=`${fmt(D.last.etape||0)} mises à jour · Démonstrations utilisées — ${src||"aucune"}${test?" · Test d’imitation — "+test:""}. Ces courbes décrivent le calcul. Le niveau se mesure en jouant.`;
  const t=D.training, im=D.imitation;
  const charts=[
    ["Débit · donnes par seconde",t,"donnes",r=>r.donnes_s],["Écart au champion · génération",D.gates,"generation",r=>r.ecart],
    ["Imitation des cartes · époque",im,"epoque",r=>r.validation.carte.precision,true],["Imitation de l’atout · époque",im,"epoque",r=>r.validation.atout.precision,true],
    ["Entropie · donnes jouées",t,"donnes",r=>r.entropie],["Perte de valeur · donnes jouées",t,"donnes",r=>r.valeur]
  ];
  $("charts").innerHTML=charts.map((c,i)=>`<div class="detail"><h3>${c[0]}<b id="m${i}"></b></h3><div class="mini" id="mini${i}"></div></div>`).join("");
  charts.forEach(([name,rows,key,get,percent],i)=>{
    const vals=rows.filter(r=>Number.isFinite(get(r))).map(r=>({x:r[key],y:get(r)*(percent?100:1)}));
    $("m"+i).textContent=vals.length?fmt(vals.at(-1).y,2)+(percent?" %":""):"";
    lineChart($("mini"+i),vals,null,null,true);
  });
}
function render(){
  counters();
  options("profil",Object.keys(D.curves));
  $("profilLabel").hidden=view!=="niveau"||!Object.keys(D.curves).length;
  if(view==="niveau"){
    const key=$("profil").value||"romand", track=D.curves[key];
    drawTrend(track);drawDuel(key);drawRanks(track);
  }else if(view==="resultats")drawEvals();else drawDetails();
}
function choose(name){
  view=name;
  document.querySelectorAll(".screen").forEach(e=>e.hidden=e.id!==view);
  document.querySelectorAll("[data-view]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
  $("title").textContent=({niveau:"Progression de l’IA",resultats:"Évaluations",details:"Entraînement"})[name];
  render();
}
document.addEventListener("click",e=>{
  const b=e.target.closest("button");if(!b)return;
  if(b.dataset.view)choose(b.dataset.view);
  if(b.dataset.unit){
    unit=b.dataset.unit;
    document.querySelectorAll("[data-unit]").forEach(t=>t.setAttribute("aria-pressed",t===b));
    drawTrend(D.curves[$("profil").value]);
  }
  if(b.dataset.duel){duelUnit=b.dataset.duel;drawDuel($("profil").value)}
  if(b.id==="showAll"){expand=!expand;drawRanks(D.curves[$("profil").value])}
});
$("profil").onchange=render;
$("evalProfil").onchange=$("evalUnit").onchange=drawEvals;
let resize;
window.addEventListener("resize",()=>{clearTimeout(resize);resize=setTimeout(render,80)});
$("stop").onclick=async()=>{
  $("stop").disabled=true;
  $("stop").textContent="Fin du lot en cours…";
  try{
    const r=await fetch("/stats/arreter",{method:"POST",headers:{"X-Jass-Session":D.session}});
    if(!r.ok)throw Error();
  }catch{window.alert("Arrêt non confirmé. Vérifiez la console avant de réessayer.")}
};
let previous=JSON.stringify(D);
async function refresh(){
  try{
    const r=await fetch("/stats/live",{cache:"no-store"});
    if(!r.ok)throw Error();
    const next=await r.json(),text=JSON.stringify(next);
    document.body.classList.remove("off");
    if(text!==previous){
      D=next;previous=text;render();
    }else counters();
  }catch{
    document.body.classList.add("off");document.body.classList.remove("live");
    $("etat").textContent="Suivi déconnecté";$("clock").textContent="Relancez STATISTIQUES.bat pour rétablir le suivi.";
  }
  setTimeout(refresh,document.hidden?7000:1500);
}
choose(!D.training.length && D.imitation.length?"details":"niveau");
if(location.protocol!=="file:")setTimeout(refresh,1500);
