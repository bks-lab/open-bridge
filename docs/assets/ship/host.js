// What differs between the sites that show this page. Here: open-bridge on GitHub Pages, with the theme and language keys of its other pages.
const root = document.documentElement, keep = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private window */ } };
export const REPO = 'https://github.com/bks-lab/open-bridge', REF = 'main';
export const home = { href: 'index.html', name: 'open-bridge' };
export const links = []; // small links under every panel, [address, text], for a site that has to name its legal pages
export const lang = () => (root.dataset.activeLang === 'de' ? 'de' : 'en');
export const setLang = (l) => { root.dataset.activeLang = root.lang = l; keep('ob-lang', l); };
export const langHref = null; // a site with one address per language names the other one here
export const dark = () => root.classList.contains('dark');
export const setDark = (d) => { root.classList.toggle('dark', d); root.dataset.themePref = d ? 'dark' : 'light'; keep('ob-theme', d ? 'dark' : 'light'); };
export const followSystem = (then) => matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => { if (root.dataset.themePref === 'system') { root.classList.toggle('dark', e.matches); then(); } });
