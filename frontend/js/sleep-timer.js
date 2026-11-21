/* Minuterie d'arrêt, partagée par les lecteurs audio et vidéo (window.SleepTimer).
   Choix : désactivée, 15 / 30 / 45 / 60 minutes, ou « fin du média en cours ». À l'échéance, le volume baisse en douceur sur les dernières
   secondes, puis la lecture est mise en pause et le volume d'origine est rétabli. Si l'utilisateur règle le volume pendant la baisse, on ne lutte pas contre lui. */
(() => {
  class SleepTimer {
    static PRESETS = [15, 30, 45, 60];                      // minutes
    static FADE = 10000;                                    // ms : durée de la baisse du volume avant l'arrêt
    static TICK = 500;                                      // ms entre deux vérifications (l'échéance est une heure absolue : un retard ne la décale pas)
    static CHOICES = ['off', ...SleepTimer.PRESETS, 'end'];

    #media;
    #endLabel;
    #onChange;
    #onStop;
    #choice = 'off';
    #endsAt = 0;
    #interval = 0;
    #volume = null;                                         // volume d'avant la baisse (null : aucune baisse en cours)
    #last = 0;                                              // dernier volume imposé par la baisse
    #fadeAbandoned = false;                                 // l'utilisateur a réglé le volume : la baisse s'arrête

    /** `endLabel` : libellé du choix « fin du média » ; `onChange()` : l'état a changé ; `onStop('time' | 'end')` : la lecture vient d'être arrêtée. */
    constructor(media, {endLabel = 'Fin du média', onChange = () => {}, onStop = () => {}} = {}) {
      this.#media = media;
      this.#endLabel = endLabel;
      this.#onChange = onChange;
      this.#onStop = onStop;
      addEventListener('pagehide', () => this.#restore());   // page quittée pendant la baisse : le volume d'origine est rendu
    }

    get choice() { return this.#choice; }
    get active() { return this.#choice !== 'off'; }
    get remainingMinutes() { return this.#choice === 'off' || this.#choice === 'end' ? 0 : Math.max(1, Math.ceil((this.#endsAt - Date.now()) / 60000)); }

    /** Libellé d'un choix (par défaut le choix actuel : avec le temps restant pour une durée). */
    label(choice = this.#choice) {
      if (choice === 'off') return 'Désactivée';
      if (choice === 'end') return this.#endLabel;
      return choice === this.#choice ? `${choice} min (reste ${this.remainingMinutes} min)` : `${choice} min`;
    }

    /** Libellé court pour un petit bouton. */
    short() {
      if (this.#choice === 'off') return 'Minuterie';
      return this.#choice === 'end' ? this.#endLabel : `${this.remainingMinutes} min`;
    }

    set(choice) {
      if (!SleepTimer.CHOICES.includes(choice)) return;
      this.#clear();
      this.#choice = choice;
      if (SleepTimer.PRESETS.includes(choice)) {
        this.#endsAt = Date.now() + choice * 60000;
        this.#interval = setInterval(() => this.#tick(), SleepTimer.TICK);
      }
      this.#onChange();
    }

    /** Choix suivant dans l'ordre : désactivée, 15, 30, 45, 60 minutes, fin du média, puis de nouveau désactivée. */
    cycle() {
      const {CHOICES} = SleepTimer;
      this.set(CHOICES[(CHOICES.indexOf(this.#choice) + 1) % CHOICES.length]);
    }

    /** Le média vient de finir : true si « fin du média » demande de s'arrêter là (la minuterie s'éteint alors). */
    consumeEnd() {
      if (this.#choice !== 'end') return false;
      this.set('off');
      this.#onStop('end');
      return true;
    }

    #tick() {
      const left = this.#endsAt - Date.now();
      if (left <= 0) return this.#fire();
      if (left <= SleepTimer.FADE && !this.#media.paused) this.#fade(left);
    }

    #fade(left) {
      if (this.#fadeAbandoned) return;
      if (this.#volume === null) {
        this.#volume = this.#media.volume;
        this.#last = this.#volume;
      } else if (Math.abs(this.#media.volume - this.#last) > 0.02) {   // volume réglé par l'utilisateur (ou ignoré par le système, comme sur iPhone)
        this.#volume = null;
        this.#fadeAbandoned = true;
        return;
      }
      this.#last = this.#volume * (left / SleepTimer.FADE);
      this.#media.volume = this.#last;
    }

    #fire() {
      this.#clear();
      this.#media.pause();
      this.#restore();
      this.#choice = 'off';
      this.#onChange();
      this.#onStop('time');
    }

    #restore() {
      if (this.#volume !== null) this.#media.volume = this.#volume;
      this.#volume = null;
      this.#fadeAbandoned = false;
    }

    #clear() {
      clearInterval(this.#interval);
      this.#interval = 0;
      this.#restore();
    }
  }

  window.SleepTimer = SleepTimer;
})();
