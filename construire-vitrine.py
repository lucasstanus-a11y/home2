#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fabrique la version publique de la régie HOME 2.

Deux états possibles, le même fichier :
  • tant que reglages.js est vide → aperçu figé, lecture seule, sans aucun montant ;
  • dès que les deux clés de la base y sont collées → l'application complète,
    avec les comptes de chacun, la saisie et le temps réel.
"""
import io, json, os, shutil, sys

SRC = '/private/tmp/claude-501/s/422575683900/scratchpad/home2'
OUT = '/Users/lucasstanus/Documents/HOME 2 /Régie (application web)/vitrine-publique'

# ═══════════════ 1. L'aperçu figé, servi tant que la base n'est pas branchée ═══════════════
# Exporté de la base de l'application le 2026-12-10. Aucun montant n'y figure.
BASE = {
  "rentrees": [
    {"id":"mxg8j0h125m8b","date":"2026-12-09","source":"Portes du Soleil","compte":"lucas",
     "statut":"promis","note":"Partenaire Principal","par":"lucas"}
  ],
  "depenses": [],
  "tournages": [],
  "prevus": [],
  "prevision": [],
  "idees": [],
  "partenaires": [
    {"id":"mxg8n2kcmkx2z","nom":"Portes Du Soleil","contact":"Xavier","statut":"attente",
     "referent":"lucas","par":"lucas"}
  ],
  "casting": [],
  "invites": [
    {"id":"inv-delerue-mxg9","nom":"de le rue","par":"lucas"}
  ],
  "dotations": [
    {"id":"mxg9427x1lpj2","date":"2026-12-09","nombre":10,"source":"Portes du Soleil","note":"","par":"lucas"}
  ],
  "forfaits": [
    {"id":"mxg94doejpgaq","date":"2026-12-09","nombre":1,"pour":["inv-delerue-mxg9"],"ou":"","note":"","par":"lucas"}
  ],
  # Le dossier de partenariat contient le budget : il reste hors de la version publique.
  "documents": [],
  "remboursements": [],
  "dispos": [],
  "reglages": []
}

# Garde-fou : aucun champ d'argent ne doit sortir dans l'aperçu.
INTERDITS = {'montant','objectif','budget','prix','total'}
def verifier(o, chemin=''):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in INTERDITS:
                sys.exit('MONTANT OUBLIÉ dans %s.%s' % (chemin, k))
            verifier(v, chemin + '.' + k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            verifier(v, chemin + '[%d]' % i)
for col, docs in BASE.items():
    verifier(docs, col)

# ═══════════════ 2. La couche « base partagée » ═══════════════
COUCHE = r"""
/* ═══════ Base partagée ═══════ */
/* Tant que reglages.js ne porte pas d'adresse, la page sert l'aperçu figé.
   Dès que les deux clés y sont collées, le même lien devient l'application vivante. */
var sb = null;
var COMPTES_BASE = ['lucas','oscar','arthur'];
var TABLE = 'regie';

function reglagesBase(){
  var r = window.REGLAGES_HOME2 || {};
  return (r.url && r.cle && r.url.indexOf('http') === 0) ? r : null;
}
function demarrerVitrine(){
  pret = true;
  var zf = $('#zone-fichier'); if(zf) zf.classList.add('masque');
  var r = reglagesBase();
  if(!r){ chargerApercu(); return; }
  var fini = false;
  setTimeout(function(){ if(!fini) etatStock('Connexion à la base…'); }, 0);
  var minuteur = setTimeout(function(){
    if(fini) return;
    fini = true; sb = null;
    chargerApercu('La base met trop de temps à répondre. ');
  }, 8000);
  import('https://esm.sh/@supabase/supabase-js@2').then(function(m){
    sb = m.createClient(r.url, r.cle);
    return lireTout();
  }).then(function(){
    if(fini) return;
    fini = true; clearTimeout(minuteur);
    ecouterBase();
    etatStock('');
  }).catch(function(e){
    if(fini) return;
    fini = true; clearTimeout(minuteur);
    console.warn(e);
    sb = null;
    chargerApercu('La base n\'a pas répondu. ');
  });
}
function chargerApercu(prefixe){
  fetch('donnees.json', {cache:'no-store'}).then(function(r){ return r.json(); }).then(function(b){
    COLS.forEach(function(c){ if(Array.isArray(b[c])) etat[c] = b[c]; });
    etat.depenses = etat.depenses.map(normDep);
    rendre();
    etatStock((prefixe||'') + '<b>Aperçu.</b> Les montants ne sont pas partagés ici.');
  }).catch(function(e){
    console.warn(e);
    etatStock((prefixe||'') + '<b>Aperçu.</b> Les données ne se sont pas chargées.');
  });
}
function lireTout(){
  return sb.from(TABLE).select('id,collection,donnees').then(function(rep){
    if(rep.error) throw rep.error;
    var par = {};
    COLS.forEach(function(c){ par[c] = []; });
    (rep.data || []).forEach(function(l){
      if(!par[l.collection]) return;
      var o = Object.assign({}, l.donnees || {});
      if(!o.id) o.id = l.id;
      par[l.collection].push(o);
    });
    COLS.forEach(function(c){
      etat[c] = trier(c, c === 'depenses' ? par[c].map(normDep) : par[c]);
    });
    rendre();
  });
}
function ecouterBase(){
  try{
    sb.channel('regie-live')
      .on('postgres_changes', {event:'*', schema:'public', table:TABLE}, function(){ lireTout(); })
      .subscribe();
  }catch(e){ console.warn(e); }
}
function ecrireBase(col, obj){
  sb.from(TABLE).upsert({id:obj.id, collection:col, donnees:obj}).then(function(rep){
    if(rep.error){ console.warn(rep.error); etatStock('<b>Pas enregistré.</b> ' + esc(rep.error.message)); }
  });
}
function effacerBase(id){
  sb.from(TABLE).delete().eq('id', id).then(function(rep){
    if(rep.error) console.warn(rep.error);
  });
}
function entrerParLaBase(qui, mdp){
  $('#err').textContent = 'Connexion…';
  sb.auth.signInWithPassword({email: qui + '@home2.film', password: mdp}).then(function(rep){
    if(rep.error){
      $('#err').textContent = "Ce n'est pas le bon mot de passe.";
      $('#mdp').select();
      return;
    }
    $('#err').textContent = '';
    moi = qui;
    try{ localStorage.setItem('home2-qui', moi); }catch(e){}
    $('#connexion').style.display = 'none';
    $('#app').classList.add('ouvert');
    demarrer();
    lireTout();
  }).catch(function(e){
    console.warn(e);
    $('#err').textContent = 'La base ne répond pas.';
  });
}
"""

# ═══════════════ 3. La page ═══════════════
s = io.open(os.path.join(SRC, 'index.html'), encoding='utf-8').read()

def rem(vieux, neuf, n=1):
    global s
    if s.count(vieux) != n:
        sys.exit('ANCRE (%d trouvée(s)) : %s' % (s.count(vieux), vieux[:90]))
    s = s.replace(vieux, neuf, n)

# le drapeau
rem("""var GENS = {""", """var VITRINE = true;
var GENS = {""")

# les réglages de la base, chargés avant le script
rem("""<title>HOME 2 — Régie</title>""",
    """<title>HOME 2 — Le film</title>
<meta name="robots" content="noindex, nofollow">
<script src="reglages.js"></script>""")

# un invité ne voit pas les pages d'argent, base branchée ou non
rem("""function voit(v){
  if(!moi) return false;
  var a = GENS[moi].acces;
  return a === 'tout' || a === 'invite' || PAGES_LIMITEES.indexOf(v) >= 0;
}""",
"""function voit(v){
  if(!moi) return false;
  var a = GENS[moi].acces;
  if(VITRINE && a === 'invite') return PAGES_LIMITEES.indexOf(v) >= 0;
  return a === 'tout' || a === 'invite' || PAGES_LIMITEES.indexOf(v) >= 0;
}""")

# la connexion passe par la base pour ceux qui y ont un compte
rem("""  if(saisi !== GENS[choisi].code){ $('#err').textContent = "Ce n'est pas le bon mot de passe."; $('#mdp').select(); return; }""",
"""  if(VITRINE && sb && COMPTES_BASE.indexOf(choisi) >= 0){ entrerParLaBase(choisi, $('#mdp').value); return; }
  if(saisi !== GENS[choisi].code){ $('#err').textContent = "Ce n'est pas le bon mot de passe."; $('#mdp').select(); return; }""")

# la déconnexion ferme aussi la session de la base
rem("""  moi = null; $('#app').classList.remove('ouvert');
  $('#connexion').style.display = 'flex'; $('#mdp').value = '';""",
"""  moi = null; $('#app').classList.remove('ouvert');
  $('#connexion').style.display = 'flex'; $('#mdp').value = '';
  if(sb){ try{ sb.auth.signOut(); }catch(e){} }""")

# l'écriture : la base si elle est là, sinon un refus net
rem("""  if(base) base.collection(col).doc(obj.id).set(obj).catch(function(e){console.warn(e)});
  else ecrireLocal();""",
"""  if(sb) ecrireBase(col, obj);
  else if(base) base.collection(col).doc(obj.id).set(obj).catch(function(e){console.warn(e)});
  else ecrireLocal();""")
rem("""  if(base) base.collection(col).doc(id).delete().catch(function(e){console.warn(e)});
  else ecrireLocal();""",
"""  if(sb) effacerBase(id);
  else if(base) base.collection(col).doc(id).delete().catch(function(e){console.warn(e)});
  else ecrireLocal();""")
rem("""function sauver(col,obj){""",
"""function sauver(col,obj){
  if(VITRINE && !sb){ etatStock('<b>Aperçu.</b> Pour modifier, il faut la base partagée.'); return; }""")
rem("""function effacer(col,id){""",
"""function effacer(col,id){
  if(VITRINE && !sb){ etatStock('<b>Aperçu.</b> Pour modifier, il faut la base partagée.'); return; }""")

# le démarrage
rem("""  if(typeof claude !== 'undefined' && claude && typeof claude.use === 'function'){
    brancher();""",
"""  if(VITRINE){
    demarrerVitrine();
  } else if(typeof claude !== 'undefined' && claude && typeof claude.use === 'function'){
    brancher();""")

# la couche, posée juste avant l'alerte forfaits
rem("""/* ═══════ Alerte forfaits ═══════ */""", COUCHE + """
/* ═══════ Alerte forfaits ═══════ */""")

# l'écran d'accueil
rem("""    <p class="ss">La régie du film</p>""",
    """    <p class="ss">Un film d'Oscar Mandin &amp; Lucas Stanus</p>""")

# ═══════════════ 4. Le dossier à publier ═══════════════
REGLAGES = """/* ════════════════════════════════════════════════════════════
   HOME 2 — l'adresse de la base partagée.

   Tant que ces deux lignes sont vides, le lien public montre un
   aperçu figé : on voit le film, mais rien ne s'enregistre.

   Pour la rendre vivante, coller ici ce que donne Supabase dans
   Project Settings → API :
     url : « Project URL »
     cle : « anon public » (celle-là est faite pour être publique,
            ce sont les règles de la base qui protègent les montants)
   ════════════════════════════════════════════════════════════ */
window.REGLAGES_HOME2 = {
  url: '',
  cle: ''
};
"""

# On écrit par-dessus sans rien effacer : le dépôt git du dossier, les réglages
# déjà remplis et le schéma de la base doivent survivre à chaque reconstruction.
if not os.path.isdir(OUT):
    os.makedirs(OUT)

io.open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(s)
io.open(os.path.join(OUT, 'donnees.json'), 'w', encoding='utf-8').write(
    json.dumps(BASE, ensure_ascii=False, indent=1))
reglages = os.path.join(OUT, 'reglages.js')
if not os.path.isfile(reglages):
    io.open(reglages, 'w', encoding='utf-8').write(REGLAGES)
else:
    print('  (reglages.js laissé tel quel)')
for f in sorted(os.listdir(SRC)):
    if f.endswith(('.jpg', '.png')):
        shutil.copy2(os.path.join(SRC, f), os.path.join(OUT, f))
io.open(os.path.join(OUT, '.nojekyll'), 'w').write('')

noms = [f for f in os.listdir(OUT) if os.path.isfile(os.path.join(OUT, f))]
poids = sum(os.path.getsize(os.path.join(OUT, f)) for f in noms)
print('Vitrine prête : %d fichiers, %.1f Mo — page de %d caractères'
      % (len(noms), poids / 1048576, len(s)))
