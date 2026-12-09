
/** Envoi de fichiers, vidéos et dossiers (déverrouillage requis). La feuille ne sert qu'à choisir les fichiers : l'envoi est
    confié à Transfers (js/transfers), qui le poursuit en arrière-plan dans un SharedWorker, même si l'on change de dossier ou de page. */
class UploadDialog {
  #sheet;
  #stage;

  constructor(sheet) {
    this.#sheet = sheet;
    this.#stage = new DropStage(sheet, () => this.#lock());      // 3e option : glisser-déposer, avec sélection vérifiée avant l'envoi
    $('uploadbtn').addEventListener('click', () => this.#open());
    $('upcancel').addEventListener('click', () => sheet.close());
    $('up-pick-files').addEventListener('click', (e) => { e.preventDefault(); $('up-in-files').click(); });
    $('up-pick-dir').addEventListener('click', (e) => { e.preventDefault(); $('up-in-dir').click(); });
    for (const id of ['up-in-files', 'up-in-dir']) {
      $(id).addEventListener('change', ({target}) => {
        const files = [...target.files];
        target.value = '';
        if (!files.length) return;
        window.Transfers.start(files, cfg.folder || '', $('upover').checked, cfg.maxUpload || 0);
        sheet.close();
      });
    }
  }

  #step(id) {
    for (const step of ['upform', 'uppick']) $(step).hidden = step !== id;
  }

  #lock() {
    $('uperr').textContent = 'Accès verrouillé : déverrouille l’accès (cadenas en haut de la page) pour envoyer des fichiers.';
    this.#step('upform');
  }

  #open() {
    this.#sheet.show('updlg');
    $('up-dest').textContent = `/${cfg.folder || ''}`;
    this.#stage.reset();                      // une ancienne sélection n'est jamais reprise à la réouverture
    if (!cfg.unlocked) { this.#lock(); return; }
    this.#step('uppick');
  }
}
