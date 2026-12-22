"use strict";

(() => {
  // Explorer tabs (Human vs AI Agent)
  const tabs = Array.from(document.querySelectorAll('[role="tab"][data-explorer]'));
  const panels = Array.from(document.querySelectorAll('[role="tabpanel"][data-explorer-panel]'));

  function selectExplorer(target) {
    for (const tab of tabs) {
      const active = tab.dataset.explorer === target;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
    }
    for (const panel of panels) {
      panel.hidden = panel.dataset.explorerPanel !== target;
    }
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => selectExplorer(tab.dataset.explorer));
    tab.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      const next = tabs[(index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length];
      selectExplorer(next.dataset.explorer);
      next.focus();
    });
  });

  // Concept selector inside the shared tag-dictionary panel
  const conceptButtons = Array.from(document.querySelectorAll("[data-concept-btn]"));
  const conceptBlocks = Array.from(document.querySelectorAll("[data-concept-block]"));

  function selectConcept(concept) {
    for (const button of conceptButtons) {
      button.setAttribute("aria-pressed", String(button.dataset.conceptBtn === concept));
    }
    for (const block of conceptBlocks) {
      block.classList.toggle("is-active", block.dataset.conceptBlock === concept);
    }
  }

  conceptButtons.forEach((button) => {
    button.addEventListener("click", () => selectConcept(button.dataset.conceptBtn));
  });
})();
