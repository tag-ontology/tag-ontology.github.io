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
    const text = locales[root.lang].messages[key] ?? locales.en.messages[key];
    return text.replace(/\{(\w+)\}/g, (placeholder, name) => variables[name] ?? placeholder);
  };

  function localizeUrl(url) {
    if (root.lang === "en") url.searchParams.delete("lang");
    else url.searchParams.set("lang", root.lang);
    return url;
  }

  function setLanguage(code) {
    root.lang = Object.hasOwn(locales, code) ? code : "en";
    if (root.dataset.title) document.title = globalThis.siteMessage(root.dataset.title);
    if (root.dataset.description) {
      document.querySelector('meta[name="description"]').content = globalThis.siteMessage(root.dataset.description);
    }
    document.querySelectorAll("[data-text]").forEach((element) => {
      element.textContent = globalThis.siteMessage(element.dataset.text);
    });
    document.querySelectorAll("[data-label]").forEach((element) => {
      element.setAttribute("aria-label", globalThis.siteMessage(element.dataset.label));
    });
    document.querySelectorAll("[data-alt]").forEach((element) => {
      element.setAttribute("alt", globalThis.siteMessage(element.dataset.alt));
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
})();
