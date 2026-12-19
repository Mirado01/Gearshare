// Aperçu local de la photo choisie (EVOL-003 ; décision de l'équipe du 2026-12-18 : script local
// limité à l'aperçu, sans dépendance externe). Rien n'est envoyé ici : le formulaire reste un envoi
// classique, et le site fonctionne sans JavaScript. Le contrôle réel est fait par le backend.
document.querySelectorAll("input[type=file][data-apercu]").forEach(function (champ) {
  var apercu = document.getElementById(champ.dataset.apercu);
  if (!apercu) { return; }
  var adresse = null;
  champ.addEventListener("change", function () {
    if (adresse) { URL.revokeObjectURL(adresse); adresse = null; }
    var fichier = champ.files && champ.files[0];
    if (!fichier || fichier.type.indexOf("image/") !== 0) { apercu.hidden = true; apercu.removeAttribute("src"); return; }
    adresse = URL.createObjectURL(fichier);
    apercu.src = adresse;
    apercu.hidden = false;
  });
});
