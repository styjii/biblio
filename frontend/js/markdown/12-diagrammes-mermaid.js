/**
 * Diagrammes Mermaid : chaque bloc ```mermaid (figure.diagram, voir SyntaxHighlighter.diagramBlock) est dessiné en SVG par la bibliothèque
 * Mermaid (vendor/mermaid.min.js, chargée seulement si le document contient un diagramme).
 * - thème clair / sombre repris des couleurs de la page, redessiné quand le thème change ;
 * - taille adaptée à la largeur du conteneur, zoom (boutons, Ctrl + molette, clavier), défilement et déplacement à la souris, plein écran ;
 * - une erreur de syntaxe n'affecte que son diagramme : message précis et code source conservé, le reste du document s'affiche normalement.
 */
class DiagramViewer {
  static MIN_SCALE = 0.2;
  static MAX_SCALE = 4;
  static STEP = 1.25;
  static READABLE = 0.7;  // sous ce rapport, un diagramme large défile plutôt que de devenir illisible (le bouton « Ajuster » force la largeur)

  #figures = [...art.querySelectorAll('figure.diagram')];
  #queue = Promise.resolve();
  #library = null;
  #counter = 0;
  #layoutFrame = 0;
  #states = new Map(); // figure -> {w, h, zoom: 'auto' | 'fit' | nombre}

  /** Terminé quand tous les diagrammes sont dessinés (ou ont échoué) : la position de lecture mémorisée en dépend. */
  ready = Promise.resolve();

  constructor() {
    if (!this.#figures.length) return;
    this.ready = this.#renderAll();
    new MutationObserver(() => this.#renderAll(true)).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
    new ResizeObserver(() => this.#scheduleLayout()).observe(sc);
    art.addEventListener('click', (e) => this.#onClick(e));
    art.addEventListener('keydown', (e) => this.#onKey(e));
    art.addEventListener('wheel', (e) => this.#onWheel(e), {passive: false});
    art.addEventListener('pointerdown', (e) => this.#onPointerDown(e));
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') this.#figures.filter((fig) => fig.classList.contains('full')).forEach((fig) => this.#toggleFull(fig, false));
    });
  }

  // ---------- bibliothèque et thème ----------

  /** Charge Mermaid une seule fois. */
  #load() {
    if (window.mermaid) return Promise.resolve();
    this.#library ??= new Promise((resolve, reject) => {
      if (!cfg.mermaid) return reject(new Error('La bibliothèque Mermaid est absente : le dossier vendor/ doit se trouver à côté de server.py.'));
      const script = document.createElement('script');
      script.src = cfg.mermaid;
      script.onload = () => (window.mermaid ? resolve() : reject(new Error('La bibliothèque Mermaid n’a pas pu démarrer.')));
      script.onerror = () => reject(new Error('La bibliothèque Mermaid n’a pas pu être chargée.'));
      document.head.appendChild(script);
    });
    return this.#library;
  }

  /** Réglages Mermaid d'après les couleurs de la page (clair ou sombre). */
  #settings() {
    const css = getComputedStyle(document.documentElement);
    const v = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
    const dark = css.colorScheme.includes('dark');
    const sans = getComputedStyle(art).getPropertyValue('--sans').trim() || 'system-ui, sans-serif';
    const text = v('--text', dark ? '#eef2ff' : '#1a2140');
    const border = v('--border', dark ? '#1e2c58' : '#dbe1f0');
    const accent = v('--accent', '#2f62ea');
    // séries de couleurs (camembert, sections, branches Git, graphiques) : teintes franches de l'application, texte lisible dessus
    const palette = (dark
      ? ['--t0', '--t2', '--t3', '--t4', '--pink', '--cyan', '--t1', '--teal', '--red', '--violet', '--green', '--orange']
      : ['--accent', '--violet', '--green', '--orange', '--pink', '--cyan', '--teal', '--red', '--t1', '--t2', '--t3', '--t4']
    ).map((name, i) => v(name, ['#2f62ea', '#7c4dff', '#2e9d5b', '#d9822b', '#d6409f', '#0ea5c6', '#0f9d9a', '#e5484d', '#e0a100', '#8a4dee', '#22a45d', '#ee7a1c'][i]));
    const onSeries = dark ? '#0a0f1f' : '#ffffff';
    const series = {};
    palette.forEach((color, i) => {
      series[`pie${i + 1}`] = color;
      series[`cScale${i}`] = color;
      series[`cScaleLabel${i}`] = onSeries;
      if (i < 8) series[`git${i}`] = color;
      if (i < 8) series[`gitBranchLabel${i}`] = onSeries;
    });
    return {
      startOnLoad: false,
      securityLevel: 'strict',
      suppressErrorRendering: true,
      theme: 'base',
      fontFamily: sans,
      themeVariables: {
        darkMode: dark,
        background: v('--surface', dark ? '#0e1731' : '#ffffff'),
        fontFamily: sans,
        fontSize: '15px',
        primaryColor: v('--accent-soft', dark ? '#17285a' : '#e8efff'),
        primaryTextColor: text,
        primaryBorderColor: accent,
        secondaryColor: v('--bg-2', dark ? '#131d3d' : '#eef2fb'),
        secondaryTextColor: text,
        secondaryBorderColor: border,
        tertiaryColor: v('--surface-2', dark ? '#142046' : '#f6f8fd'),
        tertiaryTextColor: text,
        tertiaryBorderColor: border,
        lineColor: v('--muted', dark ? '#93a0c6' : '#5b6684'),
        textColor: text,
        noteBkgColor: v('--t1s', dark ? '#3a2e0c' : '#fff3cf'),
        noteTextColor: text,
        noteBorderColor: v('--t1', '#e0a100'),
        errorBkgColor: v('--red-soft', '#ffe9ea'),
        errorTextColor: v('--red', '#e5484d'),
        ...series,
        pieTitleTextColor: text,
        pieSectionTextColor: onSeries,
        pieLegendTextColor: text,
        pieStrokeColor: v('--surface', '#ffffff'),
        pieOuterStrokeColor: border,
        pieOpacity: '1',
        xyChart: {plotColorPalette: palette.join(',')},
      },
    };
  }

  // ---------- dessin ----------

  /** Dessine (ou redessine, après un changement de thème) tous les diagrammes, l'un après l'autre. */
  #renderAll(again = false) {
    const jobs = this.#figures.filter((fig) => !again || fig.dataset.state === 'ready');
    this.#queue = this.#queue.then(async () => {
      for (const fig of jobs) await this.#draw(fig);
      progress.update();
    });
    return this.#queue;
  }

  async #draw(fig) {
    const view = fig.querySelector('.dview');
    const source = fig.querySelector('.dsrc code').textContent;
    const id = `mmd-${++this.#counter}`;
    try {
      await this.#load();
      window.mermaid.initialize(this.#settings());
      const {svg} = await window.mermaid.render(id, source);
      view.querySelector('.dcanvas')?.remove();
      const canvas = document.createElement('div');
      canvas.className = 'dcanvas';
      canvas.innerHTML = svg;
      view.appendChild(canvas);
      const el = canvas.querySelector('svg');
      if (!el) throw new Error('Mermaid n’a produit aucun dessin.');
      const box = el.viewBox?.baseVal;
      const w = box?.width || parseFloat(el.getAttribute('width')) || 600;
      const h = box?.height || parseFloat(el.getAttribute('height')) || 400;
      el.removeAttribute('width');
      el.removeAttribute('height');
      el.style.maxWidth = 'none';
      el.style.setProperty('--nw', `${Math.round(w)}px`);
      const old = this.#states.get(fig);
      this.#states.set(fig, {w, h, zoom: old?.zoom ?? 'auto'});
      view.querySelector('.derr')?.remove();
      fig.querySelector('.dsrc').hidden = true;
      fig.dataset.state = 'ready';
      this.#buildTools(fig);
      view.tabIndex = 0;
      view.setAttribute('aria-label', `Diagramme Mermaid : ${(el.querySelector('title')?.textContent || '').trim() || 'schéma'}`);
      this.#layout(fig);
    } catch (error) {
      this.#fail(fig, error);
    } finally {
      // Mermaid laisse parfois un élément de travail (ou son message d'erreur) dans la page ; le dessin inséré dans le document est conservé
      const stray = document.getElementById(id);
      if (stray && !stray.closest('.dcanvas')) stray.remove();
      document.getElementById(`d${id}`)?.remove();
    }
  }

  /** Échec : message clair + code source visible ; le reste du document n'est pas touché. */
  #fail(fig, error) {
    const view = fig.querySelector('.dview');
    const message = String(error?.message || error || 'Erreur inconnue').trim().slice(0, 900);
    view.querySelector('.dcanvas')?.remove();
    view.querySelector('.derr')?.remove();
    fig.dataset.state = 'error';
    fig.querySelector('.dtools').replaceChildren();
    fig.querySelector('.dsrc').hidden = false;
    view.removeAttribute('tabindex');
    const box = document.createElement('div');
    box.className = 'derr';
    box.setAttribute('role', 'alert');
    box.innerHTML = `${cfg.dico?.alert ?? ''}<div><strong>Diagramme Mermaid non affiché</strong><pre class="dmsg"></pre></div>`;
    box.querySelector('.dmsg').textContent = message;
    view.prepend(box);
  }

  // ---------- barre d'outils ----------

  #buildTools(fig) {
    const tools = fig.querySelector('.dtools');
    if (tools.childElementCount) return;
    const ico = cfg.dico ?? {};
    const button = (action, label, icon) => `<button type="button" class="dbtn" data-act="${action}" title="${label}" aria-label="${label}">${icon}</button>`;
    tools.innerHTML =
      button('out', 'Zoom arrière', ico.zoom_out ?? '−') +
      `<button type="button" class="dbtn dzoom" data-act="reset" title="Taille d’origine adaptée à la page" aria-label="Rétablir la taille">100 %</button>` +
      button('in', 'Zoom avant', ico.zoom_in ?? '+') +
      button('fit', 'Ajuster à la largeur', ico.fit ?? '↔') +
      button('src', 'Afficher le code Mermaid', ico.code ?? '</>') +
      button('full', 'Plein écran', ico.expand ?? '⛶');
  }

  #onClick(e) {
    const btn = e.target.closest?.('button.dbtn');
    const fig = btn?.closest('figure.diagram');
    if (!btn || !fig) return;
    const act = btn.dataset.act;
    if (act === 'in') this.#zoomBy(fig, DiagramViewer.STEP);
    else if (act === 'out') this.#zoomBy(fig, 1 / DiagramViewer.STEP);
    else if (act === 'reset') this.#setZoom(fig, 'auto');
    else if (act === 'fit') this.#setZoom(fig, 'fit');
    else if (act === 'full') this.#toggleFull(fig);
    else if (act === 'src') this.#toggleSource(fig, btn);
  }

  #toggleSource(fig, btn) {
    const src = fig.querySelector('.dsrc');
    src.hidden = !src.hidden;
    fig.classList.toggle('show-src', !src.hidden);
    const label = src.hidden ? 'Afficher le code Mermaid' : 'Afficher le diagramme';
    btn.title = label;
    btn.setAttribute('aria-label', label);
    btn.innerHTML = (src.hidden ? cfg.dico?.code : cfg.dico?.eye) ?? btn.innerHTML;
  }

  #toggleFull(fig, on = !fig.classList.contains('full')) {
    fig.classList.toggle('full', on);
    document.body.classList.toggle('md-diagram-full', this.#figures.some((f) => f.classList.contains('full')));
    const btn = fig.querySelector('[data-act="full"]');
    if (btn) {
      const label = on ? 'Quitter le plein écran' : 'Plein écran';
      btn.title = label;
      btn.setAttribute('aria-label', label);
      btn.innerHTML = (on ? cfg.dico?.shrink : cfg.dico?.expand) ?? btn.innerHTML;
    }
    this.#layout(fig);
    if (on) fig.querySelector('.dview')?.focus({preventScroll: true});
  }

  // ---------- taille et zoom ----------

  /** Échelle effective du diagramme dans son conteneur. */
  #scaleOf(fig, state) {
    const view = fig.querySelector('.dview');
    const style = getComputedStyle(view);
    const avail = Math.max(120, view.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight));
    const fit = avail / state.w;
    if (state.zoom === 'fit') return Math.min(DiagramViewer.MAX_SCALE, Math.max(DiagramViewer.MIN_SCALE, fit));
    if (state.zoom === 'auto') return Math.min(1, Math.max(DiagramViewer.READABLE, fit));
    return state.zoom;
  }

  #layout(fig) {
    const state = this.#states.get(fig);
    const svg = fig.querySelector('.dcanvas svg');
    if (!state || !svg) return;
    const scale = this.#scaleOf(fig, state);
    svg.style.width = `${Math.round(state.w * scale)}px`;
    svg.style.height = `${Math.round(state.h * scale)}px`;
    const label = fig.querySelector('.dzoom');
    if (label) label.textContent = `${Math.round(scale * 100)} %`;
    const view = fig.querySelector('.dview');
    view.classList.toggle('pannable', view.scrollWidth > view.clientWidth + 1 || view.scrollHeight > view.clientHeight + 1);
  }

  #scheduleLayout() {
    cancelAnimationFrame(this.#layoutFrame);
    this.#layoutFrame = requestAnimationFrame(() => {
      this.#figures.filter((fig) => fig.dataset.state === 'ready').forEach((fig) => this.#layout(fig));
      progress.update();
    });
  }

  #setZoom(fig, zoom, anchor) {
    const state = this.#states.get(fig);
    if (!state) return;
    const view = fig.querySelector('.dview');
    const before = this.#scaleOf(fig, state);
    // point du diagramme resté sous le curseur (ou au centre) pendant le zoom
    const rect = view.getBoundingClientRect();
    const px = (anchor?.x ?? rect.left + rect.width / 2) - rect.left;
    const py = (anchor?.y ?? rect.top + rect.height / 2) - rect.top;
    const fx = (view.scrollLeft + px) / before;
    const fy = (view.scrollTop + py) / before;
    state.zoom = zoom;
    if (typeof zoom === 'number') state.zoom = Math.min(DiagramViewer.MAX_SCALE, Math.max(DiagramViewer.MIN_SCALE, zoom));
    this.#layout(fig);
    const after = this.#scaleOf(fig, state);
    view.scrollLeft = fx * after - px;
    view.scrollTop = fy * after - py;
  }

  #zoomBy(fig, factor, anchor) {
    const state = this.#states.get(fig);
    if (state) this.#setZoom(fig, this.#scaleOf(fig, state) * factor, anchor);
  }

  #onWheel(e) {
    const fig = e.target.closest?.('figure.diagram');
    if (!fig || fig.dataset.state !== 'ready' || !(e.ctrlKey || e.metaKey) || !e.target.closest('.dview')) return;
    e.preventDefault(); // Ctrl + molette (ou pincement du pavé tactile) : zoom du diagramme, pas de la page
    this.#zoomBy(fig, e.deltaY < 0 ? DiagramViewer.STEP : 1 / DiagramViewer.STEP, {x: e.clientX, y: e.clientY});
  }

  #onKey(e) {
    const view = e.target.closest?.('.dview');
    const fig = view?.closest('figure.diagram');
    if (!fig || fig.dataset.state !== 'ready' || e.ctrlKey || e.metaKey || e.altKey) return;
    const handled = {'+': () => this.#zoomBy(fig, DiagramViewer.STEP), '=': () => this.#zoomBy(fig, DiagramViewer.STEP), '-': () => this.#zoomBy(fig, 1 / DiagramViewer.STEP), 0: () => this.#setZoom(fig, 'auto'), f: () => this.#toggleFull(fig)}[e.key];
    if (!handled) return;
    e.preventDefault();
    e.stopPropagation();
    handled();
  }

  /** Déplacement du diagramme à la souris (ou au stylet) quand il dépasse de son cadre ; au doigt, le défilement natif s'en charge. */
  #onPointerDown(e) {
    const view = e.target.closest?.('.dview.pannable');
    if (!view || e.pointerType === 'touch' || e.button !== 0 || e.target.closest('button,a,pre')) return;
    const start = {x: e.clientX, y: e.clientY, left: view.scrollLeft, top: view.scrollTop};
    view.classList.add('panning');
    view.setPointerCapture?.(e.pointerId);
    const move = (ev) => {
      view.scrollLeft = start.left - (ev.clientX - start.x);
      view.scrollTop = start.top - (ev.clientY - start.y);
    };
    const stop = () => {
      view.classList.remove('panning');
      view.removeEventListener('pointermove', move);
      view.removeEventListener('pointerup', stop);
      view.removeEventListener('pointercancel', stop);
    };
    view.addEventListener('pointermove', move);
    view.addEventListener('pointerup', stop);
    view.addEventListener('pointercancel', stop);
  }
}

const diagrams = new DiagramViewer();
