"use strict";
const $ = id => document.getElementById(id);
const fmt = (v,n=0) => Number.isFinite(v) ? v.toLocaleString("fr-FR",{minimumFractionDigits:n,maximumFractionDigits:n}) : "—";
const sign = v => Number.isFinite(v) ? (v>0?"+":"")+fmt(v,1) : "—";
const pct = x => Number.isFinite(x) ? fmt(100*x,1)+" %" : "—";
const stammName = r => safe(({"pimc:roll=strong":"PIMC fort","net:strong":"Réseau fort",net:"Réseau",pimc:"PIMC",heuristic:"Heuristique"})[r.adversaire]||r.adversaire);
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
let D=JSON.parse($("initial").textContent), unit="points", promotion=false, view="niveau", expand=false;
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
  const joint=$("joint");
  joint.hidden=!Number.isFinite(l.precision_deduction);
  if(!joint.hidden){
    joint.innerHTML=`<span class="chip">Jeu + déduction</span> <b>${pct(l.precision_deduction)}</b> des cartes cachées attribuées au bon joueur sur 96 donnes de validation · ${fmt(l.vues_deduction)} décisions étudiées`;
  }
  $("counts").innerHTML=l.type==="possession"?
    metric(0,"Donnes simulées",fmt(l.donnes))+metric(1,"Lots terminés",fmt(l.etape))+
    metric(2,"Meilleure perte",fmt(l.meilleure,4))+metric(3,"Dernier débit",fmt(l.donnes_s),"donnes/s"):rl?
    metric(0,"Donnes jouées",fmt(l.donnes))+metric(1,"Parties terminées",fmt(l.parties))+
    metric(2,"Champion actuel","G"+D.best,"· dernière G"+D.generation)+metric(3,active?"Débit du dernier lot":"Dernier débit",fmt(l.donnes_s),"donnes/s"):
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
  const coordsOf=key=>points.map(p=>X(p.x).toFixed(2)+","+Y(p[key]).toFixed(2)).join(" ");
  const coords=coordsOf(detail?"y":"avg");
  const raw=detail?"":`<polyline points="${coordsOf("y")}" fill="none" stroke="#bcbae1" stroke-width="1.6" stroke-linejoin="round"/>`;
  let grid="";
  for(let k=0;k<=Math.round((hi-lo)/step);k++){
    const value=lo+step*k,y=Y(value);
    grid+=`<path d="M${pad} ${y}H${end}" stroke="#e5e6f1"/><text x="${pad-9}" y="${y+4}" text-anchor="end">${fmt(value,step<1?step<.1?3:2:step%1?1:0)}</text>`;
  }
  const n=Math.min(points.length,Math.max(2,Math.floor(w/(detail?87:70))));
  for(let i=0;i<n;i++){
    const x=xs[Math.round(i*(points.length-1)/(n-1||1))];
    grid+=`<text x="${X(x)}" y="${h-5}" text-anchor="${i===n-1?'end':i===0?'start':'middle'}">${detail?"":"G"}${fmt(x)}</text>`;
  }
  const first=X(xs[0]),last=X(xs.at(-1)),uid=target.id;
  const dots=!detail||points.length>70?"":points.map(p=>`<circle cx="${X(p.x)}" cy="${Y(p.y)}" r="2.8" fill="#057557"/>`).join("");
  const focus=detail?"":`<g visibility="hidden"><line y1="${top}" y2="${bottom}" stroke="#518475" stroke-dasharray="3 4"/><circle r="5" fill="#6751e1" stroke="white" stroke-width="2"/></g>`;
  target.innerHTML=`<svg role="img" aria-label="${detail?'Courbe par étape':'Évolution par génération'}" viewBox="0 0 ${w} ${h}">
    <defs><linearGradient id="fill-${uid}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#8974ff" stop-opacity=".22"/><stop offset="1" stop-color="#8974ff" stop-opacity=".015"/></linearGradient></defs>
    ${grid}${raw}<polygon points="${first},${bottom} ${coords} ${last},${bottom}" fill="url(#fill-${uid})"/>
    ${base===null?"":`<path d="M${pad} ${Y(base)}H${end}" stroke="#778b82" stroke-width="1.6" stroke-dasharray="5 5"/>`}
    <polyline points="${coords}" stroke="#6751e1" stroke-linejoin="round" stroke-width="${detail?2:3}" fill="none"/>${dots}
    <circle cx="${last}" cy="${Y(points.at(-1).avg??points.at(-1).y)}" r="6" fill="#6751e1" stroke="#fffefa" stroke-width="2"/>${focus}</svg>`;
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
    tip.innerHTML=`<b>G${p.x} · ${format(p.y)}</b><br>Moyenne · ${format(p.avg)}<br>${fmt(p.d)} donnes jouées${p.ci?"<br>IC 95 % · "+interval(p.ci):""}`;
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
  const width=Number($("window").value);
  // Le journal conserve le repère G0 même si les premières générations ont été purgées.
  const values=(track?.points||[]).filter(p=>p.generation>0).slice(-width);
  const end=values.at(-1), wins=unit==="wins";
  $("units").hidden=!end;
  if(!end){
    $("summary").textContent="";
    $("legend").textContent="";
    $("graph").innerHTML=cover("En attente du premier contrôle","La courbe apparaît après la première génération évaluée.");
    return;
  }
  const value=wins?p=>p.taux_victoire*100:p=>p.ecart;
  const format=wins?x=>fmt(x,1)+" %":v=>sign(v)+" pts";
  const mean=arr=>arr.reduce((sum,p)=>sum+value(p),0)/arr.length;
  const k=Math.floor(values.length/2);
  let trend="En attente de deux mesures", style="mid";
  if(k){
    const delta=mean(values.slice(-k))-mean(values.slice(-2*k,-k));
    trend=(Math.abs(delta)<.05?"≈ 0":sign(delta))+(wins?" pt de %":" pts")+" · "+k+" dernières vs "+k+" précédentes";
    style=delta<-.05?"bad":delta>.05?"":"mid";
  }
  $("summary").innerHTML=`<div class="big"><b>${format(value(end))}</b><span>${wins?"de victoires":"par donne"} · G${end.generation}</span>
    <em class="chip ${style}" title="Moyenne des dernières générations moins celle du bloc précédent, à taille égale. Tendance indicative.">${trend}</em></div>
    <div class="note">Face au ${label(track.contre).toLowerCase()} · ${fmt(track.paires)} paires identiques, places inversées</div>`;
  const smooth=Math.min(30,Math.max(2,Math.round(Math.sqrt(values.length))));
  const points=values.map((p,i)=>({x:p.generation,y:value(p),d:p.donnes,ci:wins?null:p.ic_points,
    avg:mean(values.slice(Math.max(0,i-smooth+1),i+1))}));
  lineChart($("graph"),points,null,format);
  $("legend").innerHTML=`<span class="key"><i></i>Moyenne mobile · ${smooth} G</span><span class="key"><i class="raw"></i>Mesure par génération</span><span title="Variation descriptive sur les mêmes distributions.">Tendance indicative</span>`;
}

function portrait(king){
  const ink="#212047", accent=king?"#ffc651":"#58e5cf", suit=king?"♠":"♥";
  return `<svg class="portrait" aria-hidden="true" viewBox="0 0 92 112">
    <rect x="1" y="1" width="90" height="110" rx="10" fill="#fffaf0" stroke="${accent}" stroke-width="2"/>
    <g fill="${king?ink:'#e74660'}" font-size="17" font-weight="900" text-anchor="middle">
      <text x="13" y="20">${king?"R":"V"}</text><text x="13" y="36">${suit}</text>
      <text x="79" y="102">${suit}</text></g>
    <g transform="${king?'':'translate(92 0) scale(-1 1)'}">
      <path fill="${ink}" d="M20 101Q19 78 36 75Q17 73 27 53Q20 27 48 27Q73 28 69 54Q79 68 62 76Q73 84 72 101Z"/>
      <path fill="${accent}" d="M24 98Q22 77 47 78Q71 77 69 98Z"/>
      <path fill="#8c6cf3" d="M28 84L37 79L57 98H45Z"/>
      <path fill="#ffcc9a" d="M33 47Q50 47 55 37L65 47V60Q65 76 50 76Q32 76 33 47"/>
      <circle cx="55" cy="53" r="2.7" fill="${ink}"/><path d="M50 47L59 45M54 66Q58 68 62 63" stroke="${ink}" stroke-width="2.6" fill="none" stroke-linecap="round"/>
      ${king?`<path fill="${ink}" d="M32 50Q39 69 51 63L62 64Q71 76 49 90Q22 73 32 50"/>
        <path fill="#fff1d3" d="M37 61Q48 64 55 58Q63 55 72 63Q65 69 57 64Q45 72 37 61"/>
        <path fill="${accent}" stroke="${ink}" stroke-width="2" d="M29 39L22 17L38 26L47 10L56 26L72 17L66 39Z"/>
        <path fill="#df405b" d="M47 23L52 30L47 36L42 30Z"/>`:
        `<path fill="#7960dd" d="M23 37Q24 10 61 25L77 38H46Q24 57 23 37"/>
        <path fill="${accent}" stroke="${ink}" stroke-width="2" d="M29 36L67 30L73 39L29 45Z"/>
        <path fill="#ff637a" d="M36 35Q10 23 28 7Q41 11 36 35"/>`}
    </g></svg>`;
}
function drawDuel(profile){
  const matches=D.gates.filter(r=>r.profil===profile&&r.rencontres&&r.rival!=null);
  const latest=matches.at(-1), crown=matches.filter(r=>r.promotion).at(-1);
  const d=promotion&&crown?crown:latest;
  if(!d){
    $("duel").innerHTML='<div class="cap">Duel de sélection</div>'+cover("Champion · G"+D.best,"Le prochain duel de cette variante s’affichera ici.");
    return;
  }
  const lost=d.rencontres-d.victoires-(d.nuls||0);
  const flip=crown&&crown!==latest?`<button class="rewind" data-fight>${promotion?"Dernier duel ↗":"Dernière promotion ↗"}</button>`:"";
  const card=(king,g,w)=>`<div class="fighter">${portrait(king)}<b>G${g}</b><span>${king?"Champion":"Challenger"} · ${fmt(w)} V</span></div>`;
  $("duel").innerHTML=`<div class="row"><div class="cap">${promotion&&crown?"Prise du titre":"Dernier duel"}</div>${flip}</div>
    <div class="fight">${card(true,d.rival,lost)}<i>VS</i>${card(false,d.generation,d.victoires)}</div>
    <div class="battlebar" aria-label="Victoires du champion et du challenger"><div style="width:${100*lost/d.rencontres}%"></div><div style="width:${100*d.victoires/d.rencontres}%"></div></div>
    <h2>G${d.meilleur} ${d.promotion?"prend la couronne":"garde la couronne"}</h2>
    <p>${fmt(d.rencontres)} donnes${d.nuls?" · "+fmt(d.nuls)+" nulles":""} · ${sign(d.ecart)} pts pour G${d.generation} par donne</p>
    <div class="note">IC 95 % ${interval(d.ic_points)}${d.ic_points&&d.ic_points[0]<=0&&d.ic_points[1]>=0?" · Avantage non confirmé":""}</div>`;
}

function drawRanks(track){
  const points=(track?.points||[]).filter(p=>p.generation>0);
  $("ranks").hidden=!points.length;
  const hall=D.gates.filter(d=>d.promotion).slice(-5).reverse();
  const last=D.external?.[0];
  $("podium").hidden=!hall.length&&!last;
  $("podium").innerHTML=(hall.length?`<div class="hall"><b>♛ &nbsp; Derniers champions</b>${hall.map(h=>`<span>G${h.generation}</span>`).join("")}</div>`:"")+
    (last?`<button class="versus" data-view="resultats">Stammtisch · ${stammName(last)} · ${fmt(last.tirages)} tirages <b>${fmt(last.victoires)}/${fmt(last.rencontres)}</b> ↗</button>`:"");
  if(!points.length)return;
  const rows=points.slice(expand?0:-5).reverse().map(p=>[
    `<b>G${p.generation}</b>${D.best===p.generation?'<span class="tag">Champion</span>':""}`,fmt(p.donnes),pct(p.taux_victoire),
    score(p.ecart),interval(p.ic_points),...(expand?[score(p.gain_initial),interval(p.ic_gain)]:[])
  ]);
  $("ranks").innerHTML=`<div class="row"><h2>Face au ${label(track.contre).toLowerCase()}</h2><button id="showAll" class="link">${expand?"Réduire ↑":"Historique et gain sur G0 ↓"}</button></div>`+
    table(["Génération","Donnes jouées","Victoires","Points par donne","IC 95 % · points",...(expand?["Gain sur G0","IC 95 % du gain"]:[])],rows)+
    (expand?'<p>Jusqu’à 1 500 mesures récentes. Le gain sur G0 compare deux réseaux face au même bot. Un intervalle contenant zéro laisse le sens du progrès incertain.</p>':"");
}

function drawExternal(){
  const last=D.external?.[0];
  $("stamm").hidden=!last;
  if(!last)return;
  const rows=D.external.map(r=>[
    `G${r.generation} · ${safe(r.version)} · ${fmt(r.tirages)} tirages`,stammName(r),
    `${fmt(r.victoires)} / ${fmt(r.rencontres)}`,pct(r.taux_victoire),score(r.ecart),interval(r.ic_points),
    `${fmt(r.nous_secondes_par_donne,2)} / ${fmt(r.stamm_secondes_par_donne,2)} s`,new Date(r.date).toLocaleDateString("fr-CH")
  ]);
  const ci=last.ic_score, enough=ci && last.rencontres>=60 && ci[0]<ci[1];
  const status=!enough?"À confirmer":ci[0]>.5?"Avantage Jass":ci[1]<.5?"Avantage Stammtisch":"Écart incertain";
  $("stamm").innerHTML=`<h2>Défi Stammtisch</h2>
    <div class="big"><b>${pct(last.taux_victoire)}</b><span>de victoires face à ${stammName(last)} · dernier test</span>
    <em class="chip ${status==="Avantage Jass"?"":status==="Avantage Stammtisch"?"bad":"mid"}">${status}</em></div>
    <p>${ci?"Intervalle à 95 % du score, nuls à moitié · "+pct(ci[0])+" à "+pct(ci[1])+". ":""}Mode simple, places inversées, sans annonces ni stöck. Temps par équipe et par donne.</p>`+
    table(["Notre IA","Adversaire","Gagnées","Victoires","Pts / donne","IC 95 % · pts","Nous / eux","Date"],rows);
}
function drawPossession(){
  const rows=D.possession, current=rows.at(-1);
  $("title").textContent="Qui a les cartes ?";
  $("curveTitle").textContent="Lecture des mains cachées";
  $("units").hidden=true;
  $("summary").innerHTML=`<div class="big"><b>${fmt(current.perte,4)}</b><span>perte de validation · lot ${current.etape}</span></div>`;
  const points=rows.map(r=>({x:r.etape,y:r.perte,d:r.donnes}));
  lineChart($("graph"),points,null,null,true);
  $("legend").textContent="Par lot de 192 donnes · plus la perte baisse, mieux le réseau estime la position des cartes.";
  $("duel").innerHTML=`<div class="cap">Entraînement auxiliaire · G${D.generation}</div>
    <div class="fight">${portrait(true)}<i>?</i>${portrait(false)}</div>
    <h2>Le jeu des déductions</h2>
    <p>L’IA estime qui détient chaque carte inconnue à partir de ce qu’elle a vu à la table.</p>
    <p>La validation utilise 96 donnes à part. Pour mesurer la force de jeu, lancez EVALUER_V2.bat.</p>`;
  $("ranks").hidden=true;
  document.querySelectorAll("nav [data-view]").forEach(b=>b.hidden=b.dataset.view!=="niveau");
}
function drawEvals(){
  drawExternal();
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
  if(t.some(r=>Number.isFinite(r.precision_deduction))){
    $("intro").textContent+=" La déduction se mesure sur les mêmes 96 donnes réservées. Une perte plus basse indique de meilleures probabilités.";
    charts.unshift(["Cartes bien localisées · validation",t,"donnes",r=>r.precision_deduction,true],
                   ["Perte de déduction · validation",t,"donnes",r=>r.perte_deduction]);
  }
  $("charts").innerHTML=charts.map((c,i)=>`<div class="detail"><h3>${c[0]}<b id="m${i}"></b></h3><div class="mini" id="mini${i}"></div></div>`).join("");
  charts.forEach(([name,rows,key,get,percent],i)=>{
    const vals=rows.filter(r=>Number.isFinite(get(r))).map(r=>({x:r[key],y:get(r)*(percent?100:1)}));
    $("m"+i).textContent=vals.length?fmt(vals.at(-1).y,2)+(percent?" %":""):"";
    lineChart($("mini"+i),vals,null,null,true);
  });
}
function render(onlyCounters=false){
  counters();
  const h=D.hardware||{}, parts=[];
  if (Number.isFinite(h.cpu)) parts.push("CPU "+h.cpu+" %");
  if (Number.isFinite(h.gpu)) parts.push("GPU 0 "+h.gpu+" %","VRAM "+fmt(h.used)+" / "+fmt(h.capacity)+" Mio");
  $("materiel").hidden=!parts.length;
  $("materiel").textContent="Ensemble du PC · "+parts.join("   /   ");
  if(onlyCounters===true)return;
  options("profil",Object.keys(D.curves));
  $("profilLabel").hidden=view!=="niveau"||!Object.keys(D.curves).length;
  if(view==="niveau"){
    if(D.last.type==="possession")return drawPossession();
    const key=$("profil").value||"romand", track=D.curves[key];
    drawTrend(track);drawDuel(key);drawRanks(track);
  }else if(view==="resultats")drawEvals();else drawDetails();
}
function choose(name){
  view=name;
  document.querySelectorAll(".screen").forEach(e=>e.hidden=e.id!==view);
  document.querySelectorAll("nav [data-view]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
  $("title").textContent=({niveau:"L’arène du Jass",resultats:"Évaluations",details:"Entraînement"})[name];
  render();
}
document.addEventListener("click",e=>{
  const b=e.target.closest("button");if(!b)return;
  if(b.dataset.view){choose(b.dataset.view);window.scrollTo(0,0)}
  if(b.dataset.unit){
    unit=b.dataset.unit;
    document.querySelectorAll("[data-unit]").forEach(t=>t.setAttribute("aria-pressed",t===b));
    drawTrend(D.curves[$("profil").value]);
  }
  if(b.hasAttribute("data-fight")){promotion=!promotion;drawDuel($("profil").value)}
  if(b.id==="showAll"){expand=!expand;drawRanks(D.curves[$("profil").value])}
});
$("profil").onchange=()=>{promotion=false;render()};
$("window").onchange=()=>drawTrend(D.curves[$("profil").value]);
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
function content(data){
  if(view==="resultats")return [data.results,data.external];
  if(view==="details")return [data.training,data.imitation,data.gates,data.test,data.sources];
  return [data.curves,data.gates,data.possession,data.external,data.best];
}
async function refresh(){
  try{
    const r=await fetch("/stats/live",{cache:"no-store"});
    if(!r.ok)throw Error();
    const next=await r.json();
    document.body.classList.remove("off");
    const unchanged=JSON.stringify(content(next))===JSON.stringify(content(D));
    D=next;
    render(unchanged);
  }catch{
    document.body.classList.add("off");document.body.classList.remove("live");
    $("etat").textContent="Suivi déconnecté";$("clock").textContent="Relancez STATISTIQUES.bat pour rétablir le suivi.";
  }
  setTimeout(refresh,document.hidden?7000:1500);
}
choose(!D.training.length && D.imitation.length?"details":"niveau");
if(location.protocol!=="file:")setTimeout(refresh,1500);
