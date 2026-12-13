(() => {
  "use strict";
  const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const id = key => document.getElementById(key);
  const year = id("year"), who = id("who"), also = id("also");
  const genres = all("[data-genre]"), stories = all(".story");
  let genre = "";

  function filter() {
    const focus = year ? year.value : "all";
    const authors = [who, also].map(field => field?.value).filter(Boolean);
    let count = 0;
    for (const article of stories) {
      const { years, people, kind } = article.dataset;
      article.hidden = (focus !== "all" && !years.split(" ").includes(focus))
        || (genre !== "" && kind !== genre)
        || !authors.every(p => people.split(" ").includes(p));
      if (!article.hidden) ++count;
    }
    for (const b of genres) b.setAttribute("aria-pressed", String(b.dataset.genre === genre));
    if (id("count")) id("count").textContent = count + " 篇";
    if (id("empty")) id("empty").hidden = count > 0;
  }

  function refresh() {
    const selected = year?.value || "all";
    for (const panel of all("[data-view]")) panel.hidden = panel.dataset.view !== selected;
    filter();
  }
  function selectPerson(person) {
    genre = "";
    if (who) who.value = person;
    if (also) {
      also.value = "";
      for (const option of also.options) option.disabled = Boolean(person && option.value === person);
    }
    refresh();
  }
  year?.addEventListener("change", refresh);
  for (const b of genres) b.addEventListener("click", () => {
    genre = b.dataset.genre;
    filter();
  });
  who?.addEventListener("change", () => {
    if (also.value === who.value) also.value = "";
    for (const option of also.options) option.disabled = Boolean(who.value && option.value === who.value);
    filter();
  });
  also?.addEventListener("change", filter);
  id("clear")?.addEventListener("click", () => {
    if (year) year.value = "all";
    selectPerson("");
  });
  for (const btn of all("[data-person]")) btn.addEventListener("click", () => {
    selectPerson(btn.dataset.person);
    id("stories").scrollIntoView();
    who.focus({preventScroll: true});
  });
  for (const box of all(".comparison")) {
    const choice = box.querySelector("select");
    choice.addEventListener("change", () => {
      for (const pane of all("[data-compare-year]", box)) {
        pane.hidden = pane.dataset.compareYear !== choice.value;
      }
    });
  }
  for (const plot of all(".plot")) {
    const label = document.createElement("output");
    label.className = "hint";
    plot.after(label);
    function describe(event) {
      const rect = event.target.closest("rect");
      const text = rect?.querySelector("title")?.textContent;
      if (text) label.textContent = text;
    }
    plot.addEventListener("pointerover", describe);
    plot.addEventListener("click", describe);
  }
  refresh();
})();
