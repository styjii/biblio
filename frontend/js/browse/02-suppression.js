
/** Suppression d'un fichier ou d'un dossier (déverrouillage requis ; aucun mot de passe n'est demandé ici). */
class DeleteDialog {
  #sheet;
  #target = null;

  constructor(sheet) {
    this.#sheet = sheet;
    $('delcancel').addEventListener('click', () => sheet.close());
    $('delform').addEventListener('submit', (e) => { e.preventDefault(); this.#submit(); });
  }

  #paint() {
    const locked = !cfg.unlocked;
    $('del-locked').hidden = !locked;
    $('delok').hidden = locked;
  }

  ask(item) {
    this.#target = item;
    const folder = item.dataset.kind === 'folder';
    // corbeille active (BIBLIO_TRASH) : l'élément est déplacé, on peut le restaurer ; sinon la suppression est définitive
    const what = folder ? 'ce dossier' : 'ce fichier';
    $('del-title').textContent = cfg.trash ? `Mettre ${what} à la corbeille ?` : `Supprimer ${what} ?`;
    $('del-warn').textContent = cfg.trash ? 'Il pourra être restauré depuis la corbeille.' : (folder ? 'Le dossier et tout ce qu\'il contient seront supprimés définitivement.' : '');
    $('del-warn').hidden = !cfg.trash && !folder;
    $('delok-label').textContent = cfg.trash ? 'Mettre à la corbeille' : 'Supprimer définitivement';
    $('del-locked').textContent = `Accès verrouillé : déverrouille l'accès (cadenas en haut de la page) pour supprimer ${folder ? 'ce dossier.' : 'ce fichier.'}`;
    $('del-name').textContent = item.dataset.title;
    $('delerr').textContent = '';
    this.#paint();
    this.#sheet.show('deldlg');
  }

  #submit() {
    if (!this.#target || !cfg.canDelete || !cfg.unlocked) return;
    return runAction({
      url: `/delete?f=${this.#target.dataset.f}`, button: $('delok'), errorBox: $('delerr'),
      onLocked: () => this.#paint(), networkError: 'Échec réseau, rien n’a été supprimé.',
    });
  }
}
