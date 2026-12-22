"use strict";

(() => {
  const locales = globalThis.siteLocales;
  const select = document.getElementById("language");
  const root = document.documentElement;
  const navigation = Array.from(document.querySelectorAll("[data-local-link]"), (link) => {
    const destination = new URL(link.getAttribute("href"), window.location.href);
    if (destination.protocol === "file:" && destination.pathname.endsWith("/")) {
      destination.pathname += "index.html";
    }
    return [link, destination];
  });

  globalThis.siteMessage = (key, variables = {}) => {
    const text = locales[root.lang]?.messages?.[key] ?? locales.en?.messages?.[key];
    if (typeof text !== "string") return null;
    return text.replace(/\{(\w+)\}/g, (placeholder, name) => variables[name] ?? placeholder);
  };

  function localizeUrl(url) {
    if (root.lang === "en") url.searchParams.delete("lang");
    else url.searchParams.set("lang", root.lang);
    return url;
  }

  function setLanguage(code) {
    root.lang = Object.hasOwn(locales, code) ? code : "en";
    if (root.dataset.title) {
      const title = globalThis.siteMessage(root.dataset.title);
      if (title !== null) document.title = title;
    }
    if (root.dataset.description) {
      const desc = globalThis.siteMessage(root.dataset.description);
      const meta = document.querySelector('meta[name="description"]');
      if (desc !== null && meta) meta.content = desc;
    }
    document.querySelectorAll("[data-text]").forEach((element) => {
      const value = globalThis.siteMessage(element.dataset.text);
      if (value !== null) element.textContent = value;
    });
    document.querySelectorAll("[data-label]").forEach((element) => {
      const value = globalThis.siteMessage(element.dataset.label);
      if (value !== null) element.setAttribute("aria-label", value);
    });
    document.querySelectorAll("[data-alt]").forEach((element) => {
      const value = globalThis.siteMessage(element.dataset.alt);
      if (value !== null) element.setAttribute("alt", value);
    });
    const date = new Intl.DateTimeFormat(root.lang, { dateStyle: "medium", timeZone: "UTC" });
    document.querySelectorAll("time[data-local-date]").forEach((element) => {
      element.textContent = date.format(new Date(element.dateTime));
    });
    for (const [link, destination] of navigation) link.href = localizeUrl(destination).href;
    select.value = root.lang;
  }

  select.replaceChildren(...Object.entries(locales).map(([code, { name }]) => new Option(name, code)));
  setLanguage(new URL(window.location.href).searchParams.get("lang"));
  select.addEventListener("change", () => {
    setLanguage(select.value);
    window.history.replaceState(null, "", localizeUrl(new URL(window.location.href)));
    document.dispatchEvent(new Event("site-language-change"));
  });

  // Retain sidebar disclosure expansion choices across docs pages (outline-views.md)
  const disclosures = document.querySelectorAll("details.docs-disclosure[data-group]");
  if (disclosures.length > 0) {
    const storageKey = "tag-ontology-docs-open-groups";
    let saved = null;
    try {
      const raw = window.sessionStorage.getItem(storageKey);
      if (raw) saved = JSON.parse(raw);
    } catch {
      saved = null;
    }
    disclosures.forEach((details) => {
      const id = details.dataset.group;
      if (details.classList.contains("is-active")) {
        details.open = true;
      } else if (saved && typeof saved[id] === "boolean") {
        details.open = saved[id];
      }
      details.addEventListener("toggle", () => {
        const state = {};
        disclosures.forEach((el) => {
          state[el.dataset.group] = el.open;
        });
        try {
          window.sessionStorage.setItem(storageKey, JSON.stringify(state));
        } catch {
          // Ignore storage quota or privacy-mode errors
        }
      });
    });
  }
})();
