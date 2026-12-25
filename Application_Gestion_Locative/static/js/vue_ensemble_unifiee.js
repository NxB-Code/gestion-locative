(function () {
  'use strict';
  const source=document.getElementById('vue-ensemble-liens');
  if(!source || !location.hash) return;
  const liens=JSON.parse(source.textContent), fragment=new URLSearchParams(location.hash.slice(1));
  let noeud=null, societe=fragment.get('societe'), lecture=null;
  if(fragment.has('noeud')) noeud=fragment.get('noeud');
  if(fragment.has('carte')) {
    try { const etat=JSON.parse(fragment.get('carte')); if(etat && etat.v===1){societe=etat.societe;lecture=etat.vue;if(etat.noeud)noeud=etat.noeud.type+':'+etat.noeud.id;} } catch(_) {}
  }

  const ANCIEN_REPERE='/cartographie-patrimoine/ancien-repere';
  const existe=(cle)=>Object.prototype.hasOwnProperty.call(liens, cle);
  const versLeServeur=(cle)=>location.replace(ANCIEN_REPERE+'?cle='+encodeURIComponent(cle));
  if(noeud && existe(noeud)) { versLeServeur(noeud); return; }
  if(societe && !lecture && existe('societe:'+societe)) { versLeServeur('societe:'+societe); return; }
  if(lecture && ['societe','intermediaire','detenteur'].includes(lecture)) {
    const url=new URL(location.href);url.hash='';url.searchParams.set('lecture',lecture);
    if(societe && existe('societe:'+societe))url.searchParams.set('id_societe',societe);
    location.replace(url.href);return;
  }
  if(noeud) versLeServeur(noeud);
})();
