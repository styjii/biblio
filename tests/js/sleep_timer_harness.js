// Exécute frontend/js/sleep-timer.js avec une horloge et des minuteries simulées : choix, baisse du volume, arrêt, annulation.
const vm = require('vm'), fs = require('fs'), path = require('path');
const code = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'js', 'sleep-timer.js'), 'utf8');

let now = 5_000_000;
const intervals = new Map();
let nextId = 0;
const globalListeners = {};
const ctx = {
  window: {}, Date: class extends Date { static now() { return now; } }, Math, Number, Array,
  setInterval: (fn, ms) => { intervals.set(++nextId, {fn, ms, at: now + ms}); return nextId; },
  clearInterval: (id) => { intervals.delete(id); },
  addEventListener: (type, fn) => { (globalListeners[type] ??= []).push(fn); },
};
const advance = (ms) => {
  const end = now + ms;
  for (let due; (due = [...intervals.values()].filter((i) => i.at <= end).sort((a, b) => a.at - b.at)[0]);) {
    now = due.at; due.at += due.ms; due.fn();
  }
  now = end;
};
vm.createContext(ctx);
vm.runInContext(code, ctx);
const {SleepTimer} = ctx.window;

const media = () => ({volume: 0.8, paused: false, pauses: 0, pause() { this.paused = true; this.pauses += 1; }});
const make = (m, options = {}) => {
  const log = {changes: 0, stops: []};
  const timer = new SleepTimer(m, {endLabel: 'Fin de piste', onChange: () => { log.changes += 1; }, onStop: (why) => log.stops.push(why), ...options});
  return {timer, log};
};
const out = {};

// choix et libellés
{
  const m = media(); const {timer, log} = make(m);
  const seen = [timer.choice];
  for (let i = 0; i < 6; i++) { timer.cycle(); seen.push(timer.choice); }
  out.cycle = seen;
  timer.set('30');                                                     // choix inconnu : ignoré
  timer.set(30);
  out.libelles = {off: timer.label('off'), duree: timer.label(15), actuel: timer.label(), fin: timer.label('end'), court: timer.short(), actif: timer.active, restantes: timer.remainingMinutes};
  advance(5 * 60000);
  out.apres5min = {restantes: timer.remainingMinutes, court: timer.short()};
  timer.set('off'); out.eteinte = {court: timer.short(), actif: timer.active, intervalles: intervals.size, changements: log.changes};
}
// échéance : baisse du volume puis pause, volume d'origine rendu
{
  const m = media(); const {timer, log} = make(m);
  timer.set(15);
  advance(14 * 60000 + 30000); const avant = m.volume;                 // 30 s avant la fin : pas encore de baisse
  advance(20000); const milieu = m.volume;                              // 10 s avant la fin : début de la baisse
  advance(5000); const baisse = Math.round(m.volume * 100) / 100;       // 5 s avant la fin : volume à moitié
  advance(5000);                                                        // échéance
  out.echeance = {avant, milieu, baisse, pauses: m.pauses, volume: m.volume, choix: timer.choice, stops: log.stops, intervalles: intervals.size};
}
// l'utilisateur règle le volume pendant la baisse : on ne lutte pas contre lui
{
  const m = media(); const {timer, log} = make(m);
  timer.set(15); advance(15 * 60000 - 6000); m.volume = 0.3; advance(2000);    // réglage manuel
  const apresReglage = m.volume; advance(5000);
  out.reglageManuel = {apresReglage, volume: m.volume, pauses: m.pauses, stops: log.stops};
}
// annulation pendant la baisse : volume d'origine rendu
{
  const m = media(); const {timer} = make(m);
  timer.set(15); advance(15 * 60000 - 4000); const baisse = m.volume < 0.8; timer.set('off');
  out.annulation = {baisse, volume: m.volume, pauses: m.pauses};
}
// lecture en pause : pas de baisse ; page quittée pendant la baisse : volume rendu
{
  const m = media(); m.paused = true; const {timer} = make(m);
  timer.set(15); advance(15 * 60000 - 5000); out.enPause = {volume: m.volume}; timer.set('off');
  const n = media(); const t2 = make(n).timer;
  t2.set(15); advance(15 * 60000 - 4000); const baisse = n.volume < 0.8;
  for (const fn of globalListeners.pagehide ?? []) fn();
  out.pagehide = {baisse, volume: n.volume};
}
// fin du média
{
  const m = media(); const {timer, log} = make(m);
  out.finInactive = timer.consumeEnd();
  timer.set('end');
  advance(60 * 60000);                                                  // aucune échéance horaire en mode « fin du média »
  out.fin = {pauses: m.pauses, actif: timer.active, consomme: timer.consumeEnd(), apres: timer.active, deuxieme: timer.consumeEnd(), stops: log.stops};
}
// horloge qui saute (page en arrière-plan, minuteries ralenties) : l'échéance absolue est respectée
{
  const m = media(); const {timer, log} = make(m);
  timer.set(15); now += 20 * 60000; advance(500);
  out.retard = {pauses: m.pauses, stops: log.stops, volume: m.volume};
}
console.log(JSON.stringify(out));
