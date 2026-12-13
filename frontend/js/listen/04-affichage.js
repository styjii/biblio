
/** Tout ce que le lecteur affiche : bouton lecture, modes, volume, vitesse, barre de position, titre, pochette, écran de verrouillage. */
class PlayerView {
  #cover = $('l-cover');
  #image = $('l-img');
  #seek = $('l-seek');
  #volume = $('l-vol');
  #root = $('listen');
  #card = $('l-player');
  #raf = 0;                                                // image d'animation de la barre de position (seulement en lecture, page visible)
  #running = false;
  #lastValue = -1;
  #lastSecond = -1;
  #reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  #lastPlaying = null;
  loading = false;                                         // en attente de données : le bouton lecture tourne
  seeking = false;                                         // le curseur de position est tenu par l'utilisateur
  onPalette = null;                                        // appelé avec la couleur de la piste (le spectre la reprend)

  constructor() {
    this.#image.addEventListener('load', () => {
      this.#cover.classList.add('has-img');
      this.#image.hidden = false;
      this.#tint(Palette.fromImage(this.#image) ?? Palette.fromText($('l-title').textContent));
    });
    this.#image.addEventListener('error', () => { this.#cover.classList.remove('has-img'); this.#image.hidden = true; });
    document.addEventListener('visibilitychange', () => this.#frames(this.#running));       // page masquée : plus d'animation ; de retour : elle reprend
  }

  /** Teinte la carte du lecteur : la couleur change en douceur (transition CSS des fonds qui l'utilisent). */
  #tint(color) {
    const tuned = Palette.tune(color);
    this.#root.style.setProperty('--lc', tuned.main);
    this.#root.style.setProperty('--lc2', tuned.alt);
    this.onPalette?.(tuned);
  }

  /** Changement de piste : titre, artiste et pastilles réapparaissent en douceur (animation CSS relancée). */
  #swap() {
    if (this.#reduced) return;
    this.#card.classList.remove('lswap');
    void this.#card.offsetWidth;                           // relance l'animation même si la classe était déjà posée
    this.#card.classList.add('lswap');
  }

  /** Pendant la lecture, le curseur et son remplissage avancent à chaque image affichée (fluide) ; le reste du temps, seuls les événements de l'audio les mettent à jour. */
  #frames(on) {
    this.#running = on;
    if (on && !this.#raf && !document.hidden) this.#raf = requestAnimationFrame(this.#step);
  }

  #step = () => {
    this.#raf = 0;
    if (!this.#running || document.hidden) return;
    if (!this.seeking && isReady()) {
      const ratio = Math.min(1, audio.currentTime / audio.duration);
      this.#seek.style.setProperty('--p', `${(ratio * 100).toFixed(3)}%`);
      const value = Math.round(ratio * 10000);
      if (value !== this.#lastValue) { this.#lastValue = value; this.#seek.value = value; }
      const second = Math.floor(audio.currentTime);
      if (second !== this.#lastSecond) { this.#lastSecond = second; $('l-cur').textContent = formatTime(audio.currentTime); }
    }
    this.#raf = requestAnimationFrame(this.#step);
  };

  renderPlay(playing) {
    const button = $('b-play');
    setIcon(button, this.loading ? 'loader' : (playing ? 'pause' : 'play'));
    button.classList.toggle('loading', this.loading);
    button.setAttribute('aria-busy', String(this.loading));
    button.setAttribute('aria-label', playing ? 'Pause' : 'Lecture');
    this.#cover.classList.toggle('playing', playing && !this.loading);
    this.#card.classList.toggle('playing', playing && !this.loading);        // pochette qui s'agrandit, disque qui sort et tourne, halo qui respire
    this.#card.classList.toggle('paused', !playing);
    this.#frames(playing && !this.loading);
    if (this.#lastPlaying !== playing) {                                      // le bouton « pop » à chaque changement lecture / pause
      this.#lastPlaying = playing;
      button.classList.remove('pop'); void button.offsetWidth; button.classList.add('pop');
    }
  }

  renderModes(shuffle, repeat) {
    const shuffleButton = $('b-shuffle');
    const repeatButton = $('b-repeat');
    const label = {off: 'désactivée', all: 'toutes les pistes', one: 'cette piste'}[repeat];
    shuffleButton.classList.toggle('on', shuffle);
    shuffleButton.setAttribute('aria-pressed', String(shuffle));
    setIcon(repeatButton, repeat === 'one' ? 'repeat1' : 'repeat');
    repeatButton.classList.toggle('on', repeat !== 'off');
    repeatButton.setAttribute('aria-pressed', String(repeat !== 'off'));
    repeatButton.setAttribute('aria-label', `Répétition : ${label}`);
    repeatButton.title = `Répétition (R) : ${{off: 'aucune', all: 'tout', one: 'une piste'}[repeat]}`;
  }

  renderVolume() {
    const muted = audio.muted || audio.volume === 0;
    const percent = Math.round((audio.muted ? 0 : audio.volume) * 100);
    setIcon($('b-mute'), muted ? 'mute' : 'volume');
    $('b-mute').setAttribute('aria-pressed', String(muted));
    this.#volume.value = percent;
    this.#volume.style.setProperty('--p', `${percent}%`);
    this.#volume.setAttribute('aria-valuetext', `${percent} %`);
  }

  /** Bouton de la minuterie d'arrêt : durée restante ou « fin de piste », allumé tant qu'elle est active. */
  renderSleep(timer) {
    const button = $('b-sleep');
    button.textContent = timer.short();
    button.classList.toggle('on', timer.active);
    button.setAttribute('aria-pressed', String(timer.active));
    button.setAttribute('aria-label', `Minuterie d'arrêt : ${timer.label().toLowerCase()}`);
  }

  renderRate(rate) { $('b-rate').textContent = `${String(rate).replace('.', ',')}×`; }

  renderSeek() {
    const ready = isReady();
    const duration = ready ? audio.duration : 0;
    const percent = ready ? audio.currentTime / duration * 100 : 0;
    if (!this.seeking) this.#seek.value = this.#lastValue = Math.round(percent * 100);
    const shown = this.seeking ? this.#seek.value / 10 : percent;
    let buffered = 0;
    if (ready) {                                           // fin de la plage déjà en mémoire tampon autour de la position
      for (let i = 0; i < audio.buffered.length; i++) {
        if (audio.buffered.start(i) <= audio.currentTime + 0.25 && audio.buffered.end(i) >= audio.currentTime) {
          buffered = Math.max(buffered, audio.buffered.end(i));
        }
      }
      buffered = buffered / duration * 100;
    }
    this.#seek.style.setProperty('--p', `${shown}%`);
    this.#seek.style.setProperty('--b', `${Math.max(shown, buffered)}%`);
    $('l-cur').textContent = formatTime(this.seeking && ready ? this.#seek.value / 10000 * duration : audio.currentTime);
    $('l-dur').textContent = formatTime(duration);
    this.#seek.setAttribute('aria-valuetext', `${formatTime(audio.currentTime)} sur ${formatTime(duration)}`);
  }

  /* ----- titre, pochette, écran de verrouillage ----- */
  static coverUrl(index) { return `/cover?f=${tracks[index].q}`; }

  applyTitle(info, index) {
    const title = info?.title || tracks[index].n;
    const subtitle = [info?.artist, info?.album].filter(Boolean).join(' · ');
    if (!info) this.#swap();                                 // début de piste (les informations complètes arrivent ensuite, sans nouvelle animation)
    $('l-title').textContent = title;
    $('l-artist').textContent = subtitle;
    $('l-artist').parentElement.hidden = !subtitle;
    document.title = `${title} — Lecteur audio`;
    this.#updateSession(title, info, index);
  }

  setCover(info, index) {
    this.#cover.classList.remove('has-img');
    this.#image.hidden = true;
    this.#image.removeAttribute('src');
    if (info?.cover) this.#image.src = PlayerView.coverUrl(index);
    else this.#tint(Palette.fromText(tracks[index].n));      // sans pochette : couleur tirée du titre (la teinte de l'image la remplace dès qu'elle est chargée)
  }

  #updateSession(title, info, index) {
    if (!('mediaSession' in navigator) || !window.MediaMetadata) return;
    let artwork = [];
    if (info?.cover) {
      try { artwork = [{src: new URL(PlayerView.coverUrl(index), location.href).href, sizes: '640x640'}]; } catch { /* pas de pochette */ }
    }
    try {
      navigator.mediaSession.metadata = new MediaMetadata({
        title, artist: info?.artist || cfg.folder, album: info?.album || cfg.folder, artwork,
      });
    } catch { /* écran de verrouillage non mis à jour */ }
  }
}
