
/** La liste des pistes : lignes cliquables, piste courante, informations chargées à mesure qu'on les voit, filtre (recherche de l'en-tête). */
class TrackList {
  #box = $('l-list');
  #wraps = [];
  #rows = [];
  #current = null;
  #info;

  constructor(info, onSelect, onMore) {
    this.#info = info;
    this.#build(onSelect, onMore);
    $('search')?.addEventListener('input', () => this.applyFilter());
    addEventListener('biblio:panels', () => { if (this.#current) this.reveal(Number(this.#current.dataset.i)); });      // playlist réaffichée
  }

  #build(onSelect, onMore) {
    const observer = 'IntersectionObserver' in window
      ? new IntersectionObserver((entries) => {
        for (const {isIntersecting, target} of entries) {
          if (!isIntersecting) continue;
          observer.unobserve(target);
          this.#showInfoOf(Number(target.dataset.i));
        }
      }, {root: this.#box, rootMargin: '120px'})
      : null;
    const part = (tag, className, text = '') => Object.assign(document.createElement(tag), {className, textContent: text});

    this.#box.textContent = '';
    tracks.forEach((track, i) => {
      const wrap = part('div', 'lrow');
      wrap.dataset.i = i;
      wrap.style.setProperty('--i', Math.min(i, 12));          // apparition en cascade (les premières lignes seulement : les suivantes sont hors de vue)
      const row = part('button', 'ltrack');
      row.type = 'button';
      row.dataset.i = i;
      const num = part('span', 'num');
      const equalizer = part('span', 'eqi');
      equalizer.innerHTML = icons.eq ?? '';
      num.append(part('span', 'n', i + 1), equalizer);
      const thumb = part('span', 'lthumb');
      thumb.innerHTML = `<span class='lph'>${icons.music ?? ''}</span>`;
      const body = part('span', 'lbody');
      body.append(part('span', 'tn', track.n), part('span', 'ta', track.e));
      row.append(num, thumb, body, part('span', 'td'), part('span', 'tpill', 'En cours'));
      row.addEventListener('click', () => onSelect(i));
      const more = part('button', 'lmore');
      more.type = 'button';
      more.setAttribute('aria-haspopup', 'menu');
      more.setAttribute('aria-label', `Plus d’actions : ${track.n}`);
      more.innerHTML = icons.more ?? '';
      more.addEventListener('click', (e) => { e.stopPropagation(); onMore(more, i); });
      wrap.append(row, more);
      this.#box.appendChild(wrap);
      this.#wraps.push(wrap);
      this.#rows.push(row);
      observer?.observe(wrap);
    });
  }

  async #showInfoOf(index) {
    this.showInfo(index, await this.#info.get(index));
  }

  /** Durée, « artiste • format • débit » et vignette de la ligne, dès que le serveur a fourni les informations. */
  showInfo(index, info) {
    const row = this.#rows[index];
    if (!row || !info) return;
    this.showDuration(index, info.duration);
    const sub = [info.artist, tracks[index].e, info.bitrate ? `${info.bitrate} kbps` : ''].filter(Boolean).join(' • ');
    row.querySelector('.ta').textContent = sub;
    if (info.cover && !row.querySelector('.lthumb img')) {
      const image = Object.assign(document.createElement('img'), {alt: '', loading: 'lazy', src: PlayerView.coverUrl(index)});
      image.addEventListener('error', () => image.remove());
      row.querySelector('.lthumb').append(image);
    }
  }

  showDuration(index, seconds) {
    const cell = this.#rows[index]?.querySelector('.td');
    if (cell && seconds) cell.textContent = formatTime(seconds);
  }

  /** Marque la piste en cours ; `playing` : elle est en lecture. */
  markCurrent(index, playing) {
    if (this.#current) {
      this.#current.classList.remove('cur', 'playing');
      this.#current.removeAttribute('aria-current');
    }
    this.#current = this.#rows[index] ?? null;
    this.#current?.classList.add('cur');
    this.#current?.setAttribute('aria-current', 'true');
    this.setPlaying(playing);
  }

  setPlaying(playing) { this.#current?.classList.toggle('playing', playing); }
  markBad(index) { this.#rows[index]?.classList.add('bad'); }

  /** Fait défiler la liste elle-même (jamais la page) pour montrer la piste courante. */
  reveal(index) {
    const row = this.#wraps[index];
    if (!row) return;
    requestAnimationFrame(() => {
      this.#box.scrollTop = Math.max(0, row.offsetTop - (this.#box.clientHeight - row.offsetHeight) / 2);
    });
  }

  applyFilter() {
    const query = ($('search')?.value ?? '').trim().toLowerCase();
    this.#wraps.forEach((wrap, i) => { wrap.hidden = !!query && !tracks[i].n.toLowerCase().includes(query); });
  }
}
